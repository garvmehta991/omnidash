"""
OmniDash v2 PostgreSQL Persistence Service Layer (Sync ORM).

Replaces the legacy SQLite layer with SQLAlchemy 2.x synchronous sessions
bound to `OMNIDASH_V2_DATABASE_URL` (`omnidash_v2` in runtime, `omnidash_test`
under pytest) while preserving exact return structures for all v2 services.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import json
import logging
import time
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from v2.backend.core.config import settings
from v2.backend.core.crypto import decrypt_secret, encrypt_secret
from v2.backend.core.timeutil import IST, now_ist
from v2.backend.db.engine import get_sync_engine, run_sync_db
from v2.backend.db.models import (
    AppStateKV,
    Base,
    Course,
    CourseAttendance,
    DailyQuoteHistory,
    Deadline,
    InboxItem,
    InboxToken,
    MasteredPuzzle,
    QuickNote,
    RitualHistory,
    SystemConfig,
    TimerSession,
)

logger = logging.getLogger("omnidash.db")

# Backwards-compatible alias for any callers importing `db_conn`
db_conn = run_sync_db


def db_checkpoint() -> bool:
    """No-op compatibility stub retained for legacy test fixtures."""
    return True


def init_db(force: bool = False) -> None:
    """Ensures PostgreSQL tables exist via SQLAlchemy metadata (idempotent)."""
    engine = get_sync_engine()
    Base.metadata.create_all(engine)


# ==============================================================================
# AppStateKV Helpers (JSON runtime stores migrated to PostgreSQL)
# ==============================================================================
def db_get_app_state(key: str, default: Any = None) -> Any:
    """Reads a JSONB runtime state value from `app_state_kv`."""
    with run_sync_db() as session:
        row = session.get(AppStateKV, str(key))
        return row.value if row is not None else default


def db_set_app_state(key: str, value: Any) -> bool:
    """Atomically upserts a JSONB runtime state value into `app_state_kv`."""
    with run_sync_db() as session:
        stmt = (
            pg_insert(AppStateKV)
            .values(key=str(key), value=value, updated_at=datetime.now(IST))
            .on_conflict_do_update(
                index_elements=["key"],
                set_={"value": value, "updated_at": datetime.now(IST)},
            )
        )
        session.execute(stmt)
        return True


# ==============================================================================
# Timer Sessions DB API
# ==============================================================================
def _period_cutoff_ms(period: Optional[str]) -> Optional[int]:
    if not period or period == "all":
        return None
    cur = now_ist()
    if period == "day":
        cutoff_dt = cur.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "week":
        cutoff_dt = (cur - timedelta(days=6)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
    elif period == "month":
        cutoff_dt = (cur - timedelta(days=29)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
    else:
        return None
    return int(cutoff_dt.timestamp() * 1000)


def db_load_timer_sessions(
    limit: int = 1000,
    offset: int = 0,
    period: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Loads timer sessions from PostgreSQL ordered by timestamp descending."""
    cutoff_ms = _period_cutoff_ms(period)
    with run_sync_db() as session:
        stmt = select(TimerSession).order_by(TimerSession.timestamp.desc())
        if cutoff_ms is not None:
            stmt = stmt.where(TimerSession.timestamp >= cutoff_ms)
        stmt = stmt.limit(limit).offset(offset)
        rows = session.execute(stmt).scalars().all()
        return [
            {
                "id": r.id,
                "label": r.label,
                "tag": r.label,
                "duration_ms": int(r.duration_ms),
                "duration_minutes": round(int(r.duration_ms) / 60000),
                "timestamp": int(r.timestamp),
                "mode": r.mode,
                "course_code": r.course_code,
                "ritual_category": r.ritual_category,
                "laps_json": r.laps_json or [],
                "laps": r.laps_json or [],
                "xp_awarded": int(r.xp_awarded or 0),
            }
            for r in rows
        ]


def db_add_timer_session(session_data: Dict[str, Any]) -> bool:
    """Inserts a timer session into PostgreSQL idempotently (returns True if inserted)."""
    sid = str(session_data["id"])
    with run_sync_db() as session:
        stmt = (
            pg_insert(TimerSession)
            .values(
                id=sid,
                label=str(session_data.get("label") or "Focus Session"),
                duration_ms=int(session_data["duration_ms"]),
                timestamp=int(session_data["timestamp"]),
                mode=str(session_data.get("mode") or "focus"),
                course_code=session_data.get("course_code") or None,
                ritual_category=session_data.get("ritual_category") or None,
                laps_json=session_data.get("laps_json") or [],
                xp_awarded=int(session_data.get("xp_awarded") or 0),
            )
            .on_conflict_do_nothing(index_elements=["id"])
        )
        res = session.execute(stmt)
        return bool(res.rowcount and res.rowcount > 0)


def db_delete_timer_session(session_id: str) -> bool:
    """Deletes a timer session by ID."""
    with run_sync_db() as session:
        res = session.execute(
            delete(TimerSession).where(TimerSession.id == str(session_id))
        )
        return bool(res.rowcount and res.rowcount > 0)


def db_clear_all_timer_sessions() -> bool:
    """Deletes all recorded timer sessions atomically."""
    with run_sync_db() as session:
        session.execute(delete(TimerSession))
        return True


# ==============================================================================
# Deadlines DB API
# ==============================================================================
def is_deadline_within_retention(
    completed_at: Optional[str],
    due_date: Optional[str],
    retention_days: int = 120,
) -> bool:
    """Checks if a completed deadline is within retention period (default: 120 days)."""
    val = completed_at or due_date
    if not val:
        return True
    try:
        val_clean = str(val).strip().replace("Z", "+00:00")
        if "T" not in val_clean and len(val_clean) == 10:
            val_clean += "T00:00:00"
        dt = datetime.fromisoformat(val_clean)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=settings.IST)
        cur_ist = datetime.now(settings.IST)
        return (cur_ist - dt) <= timedelta(days=retention_days)
    except Exception:
        return True


def db_load_deadlines(
    max_completed_age_days: Optional[int] = 120,
) -> List[Dict[str, Any]]:
    """Loads deadlines sorted by (completed ASC, due_date ASC) filtered by retention window."""
    with run_sync_db() as session:
        rows = (
            session.execute(
                select(Deadline).order_by(
                    Deadline.completed.asc(), Deadline.due_date.asc()
                )
            )
            .scalars()
            .all()
        )
        result: List[Dict[str, Any]] = []
        for r in rows:
            is_comp = bool(r.completed)
            if (
                is_comp
                and max_completed_age_days is not None
                and max_completed_age_days > 0
            ):
                if not is_deadline_within_retention(
                    r.completed_at, r.due_date, retention_days=max_completed_age_days
                ):
                    continue
            result.append(
                {
                    "id": r.id,
                    "title": r.title,
                    "course": r.course,
                    "due_date": r.due_date,
                    "completed": is_comp,
                    "completed_at": r.completed_at,
                }
            )
        return result


def db_save_deadlines(deadlines: List[Dict[str, Any]]) -> bool:
    """Replaces all deadlines atomically while preserving completed_at timestamps."""
    with run_sync_db() as session:
        session.execute(delete(Deadline))
        for d in deadlines:
            comp = bool(d.get("completed"))
            comp_at = d.get("completed_at")
            if comp and not comp_at:
                comp_at = d.get("due_date") or datetime.now(settings.IST).isoformat()
            elif not comp:
                comp_at = None
            session.add(
                Deadline(
                    id=str(d["id"]),
                    title=str(d.get("title", "")),
                    course=d.get("course") or "",
                    due_date=str(d.get("due_date", "")),
                    completed=comp,
                    completed_at=comp_at,
                )
            )
        return True


def db_create_deadline(
    dl_id: str,
    title: str,
    course: str = "",
    due_date: str = "",
    completed: bool = False,
) -> Dict[str, Any]:
    """Creates a single deadline row without clobbering retained history."""
    comp = bool(completed)
    comp_at = (due_date or datetime.now(settings.IST).isoformat()) if comp else None
    with run_sync_db() as session:
        row = Deadline(
            id=str(dl_id),
            title=str(title),
            course=str(course or ""),
            due_date=str(due_date),
            completed=comp,
            completed_at=comp_at,
        )
        session.add(row)
        session.flush()
        return {
            "id": row.id,
            "title": row.title,
            "course": row.course,
            "due_date": row.due_date,
            "completed": comp,
            "completed_at": comp_at,
        }


def db_update_deadline(
    dl_id: str,
    *,
    title: Optional[str] = None,
    course: Optional[str] = None,
    due_date: Optional[str] = None,
    completed: Optional[bool] = None,
) -> Optional[Dict[str, Any]]:
    """Updates fields of an existing deadline by ID."""
    with run_sync_db() as session:
        row = session.get(Deadline, str(dl_id))
        if not row:
            return None
        if title is not None:
            row.title = str(title)
        if course is not None:
            row.course = str(course)
        if due_date is not None:
            row.due_date = str(due_date)
        if completed is not None:
            new_comp = bool(completed)
            if new_comp and not row.completed:
                row.completed_at = datetime.now(settings.IST).isoformat()
            elif not new_comp:
                row.completed_at = None
            row.completed = new_comp
        session.flush()
        return {
            "id": row.id,
            "title": row.title,
            "course": row.course,
            "due_date": row.due_date,
            "completed": bool(row.completed),
            "completed_at": row.completed_at,
        }


def db_toggle_deadline(dl_id: str) -> Optional[Dict[str, Any]]:
    """Toggles completed boolean for a deadline and sets/clears completed_at."""
    with run_sync_db() as session:
        row = session.get(Deadline, str(dl_id))
        if not row:
            return None
        new_status = not bool(row.completed)
        new_comp_at = (
            datetime.now(settings.IST).isoformat() if new_status else None
        )
        row.completed = new_status
        row.completed_at = new_comp_at
        session.flush()
        return {
            "id": row.id,
            "title": row.title,
            "course": row.course,
            "due_date": row.due_date,
            "completed": new_status,
            "completed_at": new_comp_at,
        }


def db_delete_deadline(dl_id: str) -> bool:
    """Deletes a deadline by ID."""
    with run_sync_db() as session:
        res = session.execute(delete(Deadline).where(Deadline.id == str(dl_id)))
        return bool(res.rowcount and res.rowcount > 0)


# ==============================================================================
# Courses DB API
# ==============================================================================
def db_load_courses() -> Dict[str, Any]:
    """Loads all course definitions as a dict {code: {name, url, base_attended, base_missed}}."""
    with run_sync_db() as session:
        rows = session.execute(select(Course)).scalars().all()
        return {
            r.code: {
                "name": r.name,
                "url": r.url,
                "base_attended": int(r.base_attended or 0),
                "base_missed": int(r.base_missed or 0),
            }
            for r in rows
        }


def db_upsert_course(code: str, name: str, url: str = "") -> Dict[str, Any]:
    """Creates or updates a single course entry atomically."""
    with run_sync_db() as session:
        existing = session.get(Course, code)
        if existing:
            existing.name = str(name)
            existing.url = str(url)
            row = existing
        else:
            row = Course(code=str(code), name=str(name), url=str(url), base_attended=0, base_missed=0)
            session.add(row)
        session.flush()
        return {
            "code": row.code,
            "name": row.name,
            "url": row.url,
            "base_attended": int(row.base_attended or 0),
            "base_missed": int(row.base_missed or 0),
        }


def db_delete_course(course_code: str) -> bool:
    """Deletes a course definition from the courses table."""
    with run_sync_db() as session:
        res = session.execute(delete(Course).where(Course.code == course_code))
        return bool(res.rowcount and res.rowcount > 0)


def db_save_courses(courses: Dict[str, Any], prune_removed: bool = True) -> bool:
    """Upserts courses dictionary into courses table and optionally prunes removed courses."""
    with run_sync_db() as session:
        if prune_removed:
            if courses:
                session.execute(
                    delete(Course).where(Course.code.not_in(list(courses.keys())))
                )
            else:
                session.execute(delete(Course))

        for code, info in courses.items():
            name = info.get("name", code) if isinstance(info, dict) else code
            url = info.get("url", "") if isinstance(info, dict) else str(info)
            base_att = int(info.get("base_attended", 0)) if isinstance(info, dict) else 0
            base_miss = int(info.get("base_missed", 0)) if isinstance(info, dict) else 0

            existing = session.get(Course, code)
            if existing:
                existing.name = str(name)
                existing.url = str(url)
                if base_att != 0:
                    existing.base_attended = base_att
                if base_miss != 0:
                    existing.base_missed = base_miss
            else:
                session.add(
                    Course(
                        code=str(code),
                        name=str(name),
                        url=str(url),
                        base_attended=base_att,
                        base_missed=base_miss,
                    )
                )
        return True


# ==============================================================================
# Course Attendance DB API
# ==============================================================================
def db_log_attendance(
    course_code: str,
    date: str,
    slot_id: str,
    status: str = "attended",
    notes: str = "",
) -> Dict[str, Any]:
    """Logs or updates attendance for a specific course, date, and slot."""
    norm_status = "attended" if status.lower() == "attended" else "missed"
    rec_id = f"att-{course_code}-{date}-{slot_id}"
    now_ts = int(time.time())
    with run_sync_db() as session:
        stmt = (
            pg_insert(CourseAttendance)
            .values(
                id=rec_id,
                course_code=course_code,
                date=date,
                slot_id=slot_id,
                status=norm_status,
                notes=notes,
                timestamp=now_ts,
            )
            .on_conflict_do_update(
                index_elements=["course_code", "date", "slot_id"],
                set_={
                    "status": norm_status,
                    "notes": notes,
                    "timestamp": now_ts,
                },
            )
        )
        session.execute(stmt)
        return {
            "id": rec_id,
            "course_code": course_code,
            "date": date,
            "slot_id": slot_id,
            "status": norm_status,
            "notes": notes,
            "timestamp": now_ts,
        }


def db_toggle_attendance(
    course_code: str, date: str, slot_id: str
) -> Dict[str, Any]:
    """Cycles attendance for a slot: unlogged -> attended -> missed -> unlogged."""
    with run_sync_db() as session:
        row = session.execute(
            select(CourseAttendance).where(
                CourseAttendance.course_code == course_code,
                CourseAttendance.date == date,
                CourseAttendance.slot_id == slot_id,
            )
        ).scalar_one_or_none()
        if not row:
            return db_log_attendance(course_code, date, slot_id, status="attended")
        if row.status == "attended":
            return db_log_attendance(course_code, date, slot_id, status="missed")
        session.delete(row)
        return {
            "id": None,
            "course_code": course_code,
            "date": date,
            "slot_id": slot_id,
            "status": "unlogged",
            "deleted": True,
        }


def db_delete_attendance(
    course_code: Optional[str] = None,
    date: Optional[str] = None,
    slot_id: Optional[str] = None,
    record_id: Optional[str] = None,
) -> bool:
    """Deletes an attendance record by record_id or by course_code, date, slot_id."""
    with run_sync_db() as session:
        if record_id:
            res = session.execute(
                delete(CourseAttendance).where(CourseAttendance.id == record_id)
            )
            return bool(res.rowcount and res.rowcount > 0)
        if course_code:
            stmt = delete(CourseAttendance).where(
                CourseAttendance.course_code == course_code
            )
            if date:
                stmt = stmt.where(CourseAttendance.date == date)
            if slot_id:
                stmt = stmt.where(CourseAttendance.slot_id == slot_id)
            res = session.execute(stmt)
            return bool(res.rowcount and res.rowcount > 0)
        return False


def db_get_attendance_records(
    course_code: Optional[str] = None,
    date: Optional[str] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """Fetches attendance records with optional filtering by course and/or date."""
    with run_sync_db() as session:
        stmt = select(CourseAttendance)
        if course_code:
            stmt = stmt.where(CourseAttendance.course_code == course_code)
        if date:
            stmt = stmt.where(CourseAttendance.date == date)
        stmt = stmt.order_by(
            CourseAttendance.date.desc(), CourseAttendance.timestamp.desc()
        ).limit(limit)
        rows = session.execute(stmt).scalars().all()
        return [
            {
                "id": r.id,
                "course_code": r.course_code,
                "date": r.date,
                "slot_id": r.slot_id,
                "status": r.status,
                "notes": r.notes,
                "timestamp": int(r.timestamp),
            }
            for r in rows
        ]


def db_get_attendance_counts_by_course() -> Dict[str, Dict[str, int]]:
    """Aggregates attended and missed counts grouped by course_code."""
    with run_sync_db() as session:
        stmt = select(
            CourseAttendance.course_code,
            func.sum(
                case((CourseAttendance.status == "attended", 1), else_=0)
            ).label("attended_cnt"),
            func.sum(
                case((CourseAttendance.status == "missed", 1), else_=0)
            ).label("missed_cnt"),
        ).group_by(CourseAttendance.course_code)
        rows = session.execute(stmt).all()
        return {
            r.course_code: {
                "attended": int(r.attended_cnt or 0),
                "missed": int(r.missed_cnt or 0),
            }
            for r in rows
        }


def db_update_course_baseline(
    course_code: str, base_attended: int, base_missed: int
) -> bool:
    """Updates baseline attendance numbers for a course."""
    with run_sync_db() as session:
        row = session.get(Course, course_code)
        if not row:
            return False
        row.base_attended = int(base_attended)
        row.base_missed = int(base_missed)
        return True


# ==============================================================================
# Quick Notes DB API
# ==============================================================================
def db_add_quick_note(content: str) -> Dict[str, Any]:
    """Saves a quick note into PostgreSQL `quick_notes`."""
    now_dt = datetime.now()
    now_ts = int(time.time())
    note_id = f"note-{now_ts}-{uuid.uuid4().hex[:8]}"
    created_at = now_dt.strftime("%Y-%m-%d %H:%M:%S")
    cleaned = content.strip()
    with run_sync_db() as session:
        session.add(
            QuickNote(
                id=note_id,
                content=cleaned,
                created_at=created_at,
                timestamp=now_ts,
            )
        )
    return {
        "id": note_id,
        "content": cleaned,
        "created_at": created_at,
        "timestamp": now_ts,
    }


def db_get_quick_notes(limit: int = 50) -> List[Dict[str, Any]]:
    """Retrieves recent quick notes ordered by timestamp descending."""
    with run_sync_db() as session:
        rows = (
            session.execute(
                select(QuickNote).order_by(QuickNote.timestamp.desc()).limit(limit)
            )
            .scalars()
            .all()
        )
        return [
            {
                "id": r.id,
                "content": r.content,
                "created_at": r.created_at,
                "timestamp": int(r.timestamp),
            }
            for r in rows
        ]


def db_delete_quick_note(note_id: str) -> bool:
    """Deletes a quick note by id."""
    with run_sync_db() as session:
        res = session.execute(delete(QuickNote).where(QuickNote.id == note_id))
        return bool(res.rowcount and res.rowcount > 0)


# ==============================================================================
# Daily Ritual Commitments & Streak DB API
# ==============================================================================
def db_get_ritual_history() -> Dict[str, bool]:
    """Returns map of date -> bool indicating whether all 4 tasks were completed."""
    with run_sync_db() as session:
        rows = (
            session.execute(select(RitualHistory).order_by(RitualHistory.date.asc()))
            .scalars()
            .all()
        )
        return {r.date: bool(r.completed) for r in rows}


def db_calculate_ritual_streak(as_of_date: Optional[str] = None) -> int:
    """Calculates consecutive streak of ritual completion up to as_of_date."""
    if not as_of_date:
        as_of_date = datetime.now(settings.IST).strftime("%Y-%m-%d")

    with run_sync_db() as session:
        completed_dates = set(
            session.execute(
                select(RitualHistory.date).where(RitualHistory.completed.is_(True))
            )
            .scalars()
            .all()
        )

    streak = 0
    cur_date = datetime.strptime(as_of_date, "%Y-%m-%d").date()

    if as_of_date in completed_dates:
        streak += 1
        cur_date -= timedelta(days=1)
    else:
        cur_date -= timedelta(days=1)

    while cur_date.strftime("%Y-%m-%d") in completed_dates:
        streak += 1
        cur_date -= timedelta(days=1)

    return streak


def db_get_ritual_status(target_date: Optional[str] = None) -> Dict[str, Any]:
    """Retrieves ritual checklist status and computed streak for target date (default: today IST)."""
    if not target_date:
        target_date = datetime.now(settings.IST).strftime("%Y-%m-%d")

    with run_sync_db() as session:
        row = session.get(RitualHistory, target_date)
        if row:
            commitments = {
                "math": bool(row.math),
                "prob": bool(row.prob),
                "cp": bool(row.cp),
                "course": bool(row.course),
            }
        else:
            commitments = {
                "math": False,
                "prob": False,
                "cp": False,
                "course": False,
            }

    count = sum(1 for v in commitments.values() if v)
    completed = count == 4
    streak = db_calculate_ritual_streak(target_date)
    history = db_get_ritual_history()

    return {
        "date": target_date,
        "commitments": commitments,
        "count": count,
        "completed": completed,
        "streak": streak,
        "history": history,
    }


def db_save_ritual_status(
    target_date: Optional[str] = None,
    math: bool = False,
    prob: bool = False,
    cp: bool = False,
    course: bool = False,
) -> Dict[str, Any]:
    """Upserts ritual checklist status for target date and returns updated payload."""
    if not target_date:
        target_date = datetime.now(settings.IST).strftime("%Y-%m-%d")

    m = bool(math)
    p = bool(prob)
    c = bool(cp)
    co = bool(course)
    comp = m and p and c and co
    now_iso = datetime.now(settings.IST).isoformat()

    with run_sync_db() as session:
        stmt = (
            pg_insert(RitualHistory)
            .values(
                date=target_date,
                math=m,
                prob=p,
                cp=c,
                course=co,
                completed=comp,
                updated_at=now_iso,
            )
            .on_conflict_do_update(
                index_elements=["date"],
                set_={
                    "math": m,
                    "prob": p,
                    "cp": c,
                    "course": co,
                    "completed": comp,
                    "updated_at": now_iso,
                },
            )
        )
        session.execute(stmt)

    return db_get_ritual_status(target_date)


# ==============================================================================
# System Configuration DB API
# ==============================================================================
def db_get_config(key: str, default: Any = None) -> Any:
    """Reads a JSONB or string value from `system_config` table."""
    with run_sync_db() as session:
        row = session.get(SystemConfig, str(key))
        if not row:
            return default
        val = row.value
        if val is None:
            return default
        if isinstance(val, str):
            try:
                return json.loads(val)
            except Exception:
                return val
        return val


def db_set_config(key: str, value: Any) -> bool:
    """Saves a JSON-serializable value to PostgreSQL `system_config` table."""
    with run_sync_db() as session:
        stmt = (
            pg_insert(SystemConfig)
            .values(
                key=str(key),
                value=value,
                updated_at=datetime.now(IST),
            )
            .on_conflict_do_update(
                index_elements=["key"],
                set_={"value": value, "updated_at": datetime.now(IST)},
            )
        )
        session.execute(stmt)
        return True


# ==============================================================================
# Inbox Tokens & Items DB API
# ==============================================================================
def db_save_inbox_token(token_data: Dict[str, Any]) -> bool:
    """Saves or updates encrypted OAuth token credentials for Gmail connector."""
    now_iso = datetime.now().isoformat()
    token_id = str(token_data.get("id", "primary"))
    raw_access = str(token_data.get("access_token", ""))
    raw_refresh = str(token_data.get("refresh_token", ""))

    enc_access = encrypt_secret(raw_access) if raw_access else ""
    enc_refresh = encrypt_secret(raw_refresh) if raw_refresh else None
    token_expiry = str(token_data.get("token_expiry", ""))
    scopes = str(
        token_data.get("scopes", "https://www.googleapis.com/auth/gmail.readonly")
    )

    with run_sync_db() as session:
        existing = session.get(InboxToken, token_id)
        if existing:
            existing.access_token = enc_access
            if enc_refresh:
                existing.refresh_token = enc_refresh
            existing.token_expiry = token_expiry
            existing.scopes = scopes
            existing.updated_at = now_iso
        else:
            session.add(
                InboxToken(
                    id=token_id,
                    access_token=enc_access,
                    refresh_token=enc_refresh,
                    token_expiry=token_expiry,
                    scopes=scopes,
                    created_at=now_iso,
                    updated_at=now_iso,
                )
            )
        return True


def db_get_inbox_token(token_id: str = "primary") -> Optional[Dict[str, Any]]:
    """Retrieves and decrypts OAuth token credentials."""
    with run_sync_db() as session:
        row = session.get(InboxToken, token_id)
        if not row:
            return None
        try:
            access_token = decrypt_secret(row.access_token) if row.access_token else ""
            refresh_token = decrypt_secret(row.refresh_token) if row.refresh_token else None
        except ValueError:
            logger.warning("Stored OAuth token '%s' could not be decrypted with current key", token_id)
            return None
        return {
            "id": row.id,
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_expiry": row.token_expiry,
            "scopes": row.scopes,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }


def db_delete_inbox_token(token_id: str = "primary") -> bool:
    """Removes stored OAuth credentials."""
    with run_sync_db() as session:
        session.execute(delete(InboxToken).where(InboxToken.id == token_id))
        return True


def _format_inbox_model(row: InboxItem) -> Dict[str, Any]:
    att = row.attachments
    if isinstance(att, str):
        try:
            att = json.loads(att)
        except Exception:
            att = []
    elif not isinstance(att, list):
        att = []
    return {
        "id": row.id,
        "msg_id": row.msg_id,
        "subject": row.subject,
        "sender": row.sender,
        "snippet": row.snippet,
        "body": row.body if row.body is not None else row.snippet,
        "html_body": row.html_body or "",
        "attachments": att,
        "guessed_date": row.guessed_date,
        "course": row.course,
        "category": row.category or "academic",
        "confidence": row.confidence or "medium",
        "status": row.status,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def db_save_inbox_item(item: Dict[str, Any]) -> bool:
    """Saves or enriches a parsed inbox event candidate (deduplicated by msg_id)."""
    now_iso = datetime.now().isoformat()
    item_id = str(item.get("id") or uuid.uuid4().hex[:12])
    msg_id = str(item.get("msg_id", ""))
    if not msg_id:
        return False

    subject = str(item.get("subject", "Untitled Event"))
    sender = str(item.get("sender", ""))
    snippet = str(item.get("snippet", ""))
    body = str(item.get("body") or snippet)
    html_body = str(item.get("html_body") or "")
    raw_att = item.get("attachments")
    if isinstance(raw_att, str):
        try:
            att_list = json.loads(raw_att)
        except Exception:
            att_list = []
    elif isinstance(raw_att, list):
        att_list = raw_att
    else:
        att_list = []

    with run_sync_db() as session:
        existing = session.execute(
            select(InboxItem).where(InboxItem.msg_id == msg_id)
        ).scalar_one_or_none()
        if existing:
            changed = False
            if body and not existing.body:
                existing.body = body
                changed = True
            if html_body and not existing.html_body:
                existing.html_body = html_body
                changed = True
            if att_list and not existing.attachments:
                existing.attachments = att_list
                changed = True
            if changed:
                existing.updated_at = now_iso
            return False

        session.add(
            InboxItem(
                id=item_id,
                msg_id=msg_id,
                subject=subject,
                sender=sender,
                snippet=snippet,
                body=body,
                html_body=html_body,
                attachments=att_list,
                guessed_date=str(item.get("guessed_date") or ""),
                course=str(item.get("course", "")),
                category=str(item.get("category", "academic")),
                confidence=str(item.get("confidence", "medium")),
                status=str(item.get("status", "pending")),
                created_at=now_iso,
                updated_at=now_iso,
            )
        )
        return True


def db_has_inbox_item(msg_id: str) -> bool:
    if not msg_id:
        return False
    with run_sync_db() as session:
        res = session.execute(
            select(InboxItem.id).where(InboxItem.msg_id == msg_id).limit(1)
        ).first()
        return res is not None


def db_get_existing_inbox_msg_ids(msg_ids: List[str]) -> set:
    if not msg_ids:
        return set()
    with run_sync_db() as session:
        existing = set()
        for i in range(0, len(msg_ids), 500):
            chunk = msg_ids[i : i + 500]
            rows = (
                session.execute(
                    select(InboxItem.msg_id).where(InboxItem.msg_id.in_(chunk))
                )
                .scalars()
                .all()
            )
            existing.update(rows)
        return existing


def db_list_inbox_items(
    status: str = "pending", limit: int = 50
) -> List[Dict[str, Any]]:
    """Lists inbox candidates by status ordered by newest first."""
    with run_sync_db() as session:
        stmt = select(InboxItem).order_by(InboxItem.created_at.desc()).limit(limit)
        if status != "all":
            stmt = stmt.where(InboxItem.status == status)
        rows = session.execute(stmt).scalars().all()
        return [_format_inbox_model(r) for r in rows]


def db_get_inbox_item(item_id: str) -> Optional[Dict[str, Any]]:
    """Retrieves an inbox candidate by ID."""
    with run_sync_db() as session:
        row = session.get(InboxItem, item_id)
        return _format_inbox_model(row) if row else None


def db_update_inbox_item_status(item_id: str, status: str) -> bool:
    """Updates status of an inbox candidate (pending -> saved | dismissed)."""
    now_iso = datetime.now().isoformat()
    with run_sync_db() as session:
        row = session.get(InboxItem, item_id)
        if not row:
            return False
        row.status = status
        row.updated_at = now_iso
        return True


def db_clear_pending_inbox_items() -> int:
    """Marks all pending inbox candidates as dismissed and returns the updated count."""
    now_iso = datetime.now().isoformat()
    with run_sync_db() as session:
        rows = (
            session.execute(select(InboxItem).where(InboxItem.status == "pending"))
            .scalars()
            .all()
        )
        for row in rows:
            row.status = "dismissed"
            row.updated_at = now_iso
        return len(rows)


# -----------------------------------------------------------------------------
# Mastered Puzzles & SM-2 Spaced Repetition Helpers
# -----------------------------------------------------------------------------
def compute_sm2_next(
    ease_factor: float = 2.5,
    interval_days: int = 1,
    repetitions: int = 0,
    quality: int = 4,
    now_ts: Optional[int] = None,
) -> Dict[str, Any]:
    """Compute next SM-2 scheduling state for quality in 0..5 (1=Again, 3=Hard, 4=Good, 5=Easy)."""
    ts = int(now_ts if now_ts is not None else time.time())
    q = max(0, min(5, int(quality)))
    ef = float(ease_factor or 2.5)
    reps = max(0, int(repetitions or 0))
    prev_interval = max(1, int(interval_days or 1))

    new_ef = round(
        max(1.3, ef + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))),
        2,
    )

    if q < 3:
        # Again: reset repetition streak, re-queue in 10 minutes
        new_reps = 0
        new_interval = 0
        next_review_at = ts + 600
    else:
        new_reps = reps + 1
        if q == 3:
            if reps == 0:
                new_interval = 1
            elif reps == 1:
                new_interval = 3
            else:
                new_interval = max(1, round(prev_interval * 1.2))
        elif q == 4:
            if reps == 0:
                new_interval = 1
            elif reps == 1:
                new_interval = 6
            else:
                new_interval = max(1, round(prev_interval * new_ef))
        else:  # q >= 5 (Easy)
            if reps == 0:
                new_interval = 4
            elif reps == 1:
                new_interval = 8
            else:
                new_interval = max(1, round(prev_interval * new_ef * 1.3))
        next_review_at = ts + new_interval * 86400

    return {
        "ease_factor": new_ef,
        "interval_days": new_interval,
        "repetitions": new_reps,
        "next_review_at": next_review_at,
        "last_quality": q,
        "timestamp": ts,
    }


def compute_sm2_previews(
    ease_factor: float = 2.5,
    interval_days: int = 1,
    repetitions: int = 0,
) -> Dict[str, str]:
    """Human-readable next-interval preview labels for quality buttons (1, 3, 4, 5)."""
    previews: Dict[str, str] = {}
    for label, q in (("again", 1), ("hard", 3), ("good", 4), ("easy", 5)):
        res = compute_sm2_next(ease_factor, interval_days, repetitions, q, now_ts=0)
        days = res["interval_days"]
        previews[label] = "10m" if days <= 0 else f"{days}d"
    return previews


def db_list_mastered_puzzles() -> List[Dict[str, Any]]:
    with run_sync_db() as session:
        rows = (
            session.execute(
                select(MasteredPuzzle).order_by(MasteredPuzzle.timestamp.desc())
            )
            .scalars()
            .all()
        )
        return [
            {
                "puzzle_id": r.puzzle_id,
                "title": r.title,
                "mastered_at": r.mastered_at,
                "timestamp": int(r.timestamp),
                "ease_factor": float(getattr(r, "ease_factor", 2.5) or 2.5),
                "interval_days": int(getattr(r, "interval_days", 1) or 0),
                "repetitions": int(getattr(r, "repetitions", 0) or 0),
                "next_review_at": int(getattr(r, "next_review_at", 0) or 0),
                "last_quality": int(getattr(r, "last_quality", 4) or 4),
            }
            for r in rows
        ]


def db_get_mastered_puzzle_ids() -> List[str]:
    with run_sync_db() as session:
        return list(
            session.execute(
                select(MasteredPuzzle.puzzle_id).order_by(
                    MasteredPuzzle.timestamp.desc()
                )
            )
            .scalars()
            .all()
        )


def db_is_puzzle_mastered(puzzle_id: str) -> bool:
    with run_sync_db() as session:
        return session.get(MasteredPuzzle, puzzle_id) is not None


def db_record_puzzle_review(
    puzzle_id: str,
    quality: int,
    title: str = "",
    now_ts: Optional[int] = None,
) -> Dict[str, Any]:
    """Record an SM-2 review rating (1=Again, 3=Hard, 4=Good, 5=Easy) for a puzzle."""
    from v2.backend.services.puzzles import migrate_legacy_puzzle_identifier

    stable_id = migrate_legacy_puzzle_identifier(puzzle_id) or puzzle_id
    ts = int(now_ts if now_ts is not None else time.time())
    now_iso = datetime.fromtimestamp(ts).isoformat()

    with run_sync_db() as session:
        existing = session.get(MasteredPuzzle, stable_id)
        prev_ef = float(existing.ease_factor) if existing else 2.5
        prev_interval = int(existing.interval_days) if existing else 1
        prev_reps = int(existing.repetitions) if existing else 0
        resolved_title = title or (existing.title if existing else "")

        sm2 = compute_sm2_next(
            ease_factor=prev_ef,
            interval_days=prev_interval,
            repetitions=prev_reps,
            quality=quality,
            now_ts=ts,
        )

        stmt = (
            pg_insert(MasteredPuzzle)
            .values(
                puzzle_id=stable_id,
                title=resolved_title,
                mastered_at=now_iso,
                timestamp=ts,
                ease_factor=sm2["ease_factor"],
                interval_days=sm2["interval_days"],
                repetitions=sm2["repetitions"],
                next_review_at=sm2["next_review_at"],
                last_quality=sm2["last_quality"],
            )
            .on_conflict_do_update(
                index_elements=["puzzle_id"],
                set_={
                    "title": resolved_title,
                    "mastered_at": now_iso,
                    "timestamp": ts,
                    "ease_factor": sm2["ease_factor"],
                    "interval_days": sm2["interval_days"],
                    "repetitions": sm2["repetitions"],
                    "next_review_at": sm2["next_review_at"],
                    "last_quality": sm2["last_quality"],
                },
            )
        )
        session.execute(stmt)
        return {
            "puzzle_id": stable_id,
            "title": resolved_title,
            "mastered_at": now_iso,
            **sm2,
        }


def db_set_puzzle_mastered(
    puzzle_id: str, title: str = "", mastered: bool = True
) -> bool:
    from v2.backend.services.puzzles import migrate_legacy_puzzle_identifier

    stable_id = migrate_legacy_puzzle_identifier(puzzle_id) or puzzle_id
    with run_sync_db() as session:
        if mastered:
            now_iso = datetime.now().isoformat()
            now_ts = int(time.time())
            next_due = now_ts + 86400
            stmt = (
                pg_insert(MasteredPuzzle)
                .values(
                    puzzle_id=stable_id,
                    title=title,
                    mastered_at=now_iso,
                    timestamp=now_ts,
                    ease_factor=2.5,
                    interval_days=1,
                    repetitions=1,
                    next_review_at=next_due,
                    last_quality=4,
                )
                .on_conflict_do_update(
                    index_elements=["puzzle_id"],
                    set_={
                        "title": title,
                        "mastered_at": now_iso,
                        "timestamp": now_ts,
                        "next_review_at": next_due,
                    },
                )
            )
            session.execute(stmt)
        else:
            session.execute(
                delete(MasteredPuzzle).where(MasteredPuzzle.puzzle_id == stable_id)
            )
        return True


def db_bulk_sync_mastered_puzzles(raw_identifiers: List[Any]) -> List[str]:
    from v2.backend.services.puzzles import (
        load_quant_puzzles,
        migrate_legacy_puzzle_identifier,
    )

    puzzles = load_quant_puzzles()
    puzzles_by_id = {p["id"]: p for p in puzzles}
    now_iso = datetime.now().isoformat()
    now_ts = int(time.time())
    next_due = now_ts + 86400

    with run_sync_db() as session:
        for raw_id in raw_identifiers or []:
            stable_id = migrate_legacy_puzzle_identifier(raw_id, puzzles)
            if stable_id:
                title = puzzles_by_id.get(stable_id, {}).get("title", "")
                stmt = (
                    pg_insert(MasteredPuzzle)
                    .values(
                        puzzle_id=stable_id,
                        title=title,
                        mastered_at=now_iso,
                        timestamp=now_ts,
                        ease_factor=2.5,
                        interval_days=1,
                        repetitions=1,
                        next_review_at=next_due,
                        last_quality=4,
                    )
                    .on_conflict_do_nothing(index_elements=["puzzle_id"])
                )
                session.execute(stmt)
        return list(
            session.execute(
                select(MasteredPuzzle.puzzle_id).order_by(
                    MasteredPuzzle.timestamp.desc()
                )
            )
            .scalars()
            .all()
        )


# -----------------------------------------------------------------------------
# Daily Quotes History DB API
# -----------------------------------------------------------------------------
def db_get_daily_quote(date_str: str) -> Optional[Dict[str, Any]]:
    with run_sync_db() as session:
        row = session.get(DailyQuoteHistory, date_str)
        if not row:
            return None
        return {
            "date": row.date,
            "text": row.text,
            "author": row.author,
            "source": row.source,
            "timestamp": int(row.timestamp),
        }


def db_save_daily_quote(
    date_str: str, text_val: str, author: str, source: str = "curated"
) -> bool:
    now_ts = int(time.time())
    with run_sync_db() as session:
        stmt = (
            pg_insert(DailyQuoteHistory)
            .values(
                date=date_str,
                text=text_val,
                author=author,
                source=source,
                timestamp=now_ts,
            )
            .on_conflict_do_update(
                index_elements=["date"],
                set_={
                    "text": text_val,
                    "author": author,
                    "source": source,
                    "timestamp": now_ts,
                },
            )
        )
        session.execute(stmt)
        return True


def db_get_recent_quote_texts(limit: int = 180) -> List[str]:
    with run_sync_db() as session:
        return list(
            session.execute(
                select(DailyQuoteHistory.text)
                .order_by(DailyQuoteHistory.timestamp.desc())
                .limit(limit)
            )
            .scalars()
            .all()
        )
