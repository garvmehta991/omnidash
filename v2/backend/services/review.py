"""
Sunday Weekly Review & Unfinished Task Rollover Service (PostgreSQL 16).

Builds an interactive weekly review by enriching `compile_weekly_digest()` with:
  - Per-course & per-mode TimerSession focus breakdown (`hours_by_course`)
  - Configurable Daily Habit Mode status & combined streak (`habits`)
  - Solved problems summary across Quant Puzzles (SM-2), Codeforces, Typing, and 7d XP
  - Overdue / due-today unfinished tasks ready for 1-click rollover to next week
    with dual-sync across both `deadlines` and `timetable_events`.
"""

from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select

from v2.backend.core.timeutil import IST, now_ist
from v2.backend.db.engine import run_sync_db
from v2.backend.db.models import ArenaXpLedger
from v2.backend.services.codeforces import get_cf_stats
from v2.backend.services.config import load_courses, load_deadlines, update_deadline
from v2.backend.services.db import db_list_mastered_puzzles, db_load_timer_sessions
from v2.backend.services.digest import compile_weekly_digest
from v2.backend.services.habits import get_habit_status
from v2.backend.services.puzzles import get_due_puzzles
from v2.backend.services.schedule_sync import (
    parse_schedule_datetime_ist,
    upsert_timetable_event_from_due,
)
from v2.backend.services.typing import load_typing_stats


def _session_dt_ist(raw_ts: Any) -> Optional[datetime]:
    try:
        val = float(raw_ts)
    except (TypeError, ValueError):
        return None
    if val <= 0:
        return None
    sec = val / 1000.0 if val > 1e11 else val
    try:
        return datetime.fromtimestamp(sec, tz=IST)
    except (OSError, OverflowError, ValueError):
        return None


def _compute_hours_by_course(days: int = 7) -> List[Dict[str, Any]]:
    now = now_ist()
    cutoff_date = (now - timedelta(days=days - 1)).date()
    today_date = now.date()

    sessions = db_load_timer_sessions()
    courses = load_courses()
    buckets: Dict[str, Dict[str, Any]] = {}

    for s in sessions:
        dt = _session_dt_ist(s.get("timestamp"))
        dur_ms = int(s.get("duration_ms") or 0)
        if dt is None or dur_ms <= 0:
            continue
        s_date = dt.date()
        if s_date < cutoff_date or s_date > today_date:
            continue

        course_code = str(s.get("course_code") or "").strip()
        mode = str(s.get("mode") or "focus").strip().lower()
        label_raw = str(s.get("label") or "").strip()

        if course_code:
            key = f"course:{course_code}"
            c_info = courses.get(course_code, {})
            c_name = c_info.get("name", "") if isinstance(c_info, dict) else ""
            display_label = f"{course_code} · {c_name}" if c_name else course_code
        elif label_raw and label_raw.lower() not in ("focus session", "pomodoro", "focus"):
            key = f"label:{label_raw.lower()}"
            display_label = label_raw
        else:
            key = f"mode:{mode}"
            display_label = {
                "focus": "Deep Work / Focus",
                "pomodoro": "Pomodoro Sprints",
                "class": "Class Revision",
                "contest": "Contest Prep",
            }.get(mode, mode.title() or "Deep Work")

        bucket = buckets.setdefault(
            key,
            {
                "key": key,
                "label": display_label,
                "course_code": course_code,
                "mode": mode,
                "minutes": 0.0,
                "hours": 0.0,
                "sessions": 0,
            },
        )
        bucket["minutes"] += dur_ms / 60000.0
        bucket["sessions"] += 1

    rows = []
    for bucket in buckets.values():
        mins = round(bucket["minutes"], 1)
        rows.append(
            {
                **bucket,
                "minutes": mins,
                "hours": round(mins / 60.0, 2),
            }
        )
    rows.sort(key=lambda item: item["minutes"], reverse=True)
    return rows


def _extract_unfinished_tasks(today_str: str) -> List[Dict[str, Any]]:
    deadlines = load_deadlines()
    unfinished: List[Dict[str, Any]] = []
    for dl in deadlines:
        if dl.get("completed"):
            continue
        due_raw = str(dl.get("due_date") or "").strip()
        date_part = due_raw[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", due_raw) else ""
        if not date_part or date_part <= today_str:
            unfinished.append(
                {
                    "id": dl["id"],
                    "title": dl.get("title", ""),
                    "course": dl.get("course", ""),
                    "due_date": due_raw,
                    "overdue": bool(date_part and date_part < today_str),
                }
            )
    unfinished.sort(key=lambda d: (d["due_date"] or "9999-99-99", d["title"].lower()))
    return unfinished


def _xp_earned_7d() -> int:
    cutoff = now_ist() - timedelta(days=7)
    try:
        with run_sync_db() as session:
            res = session.execute(
                select(func.coalesce(func.sum(ArenaXpLedger.xp_delta), 0)).where(
                    ArenaXpLedger.created_at >= cutoff
                )
            ).scalar_one_or_none()
            return int(res or 0)
    except Exception:
        return 0


def build_sunday_review() -> Dict[str, Any]:
    """Assemble enhanced Sunday Review payload combining base weekly digest & live telemetry."""
    now = now_ist()
    today_str = now.strftime("%Y-%m-%d")
    cutoff_ts = int(time.time()) - 7 * 86400

    digest = compile_weekly_digest()
    hours_by_course = _compute_hours_by_course(days=7)
    habit_status = get_habit_status(today_str)
    puzzle_rows = db_list_mastered_puzzles()
    puzzles_due = get_due_puzzles(limit=3)
    typing = load_typing_stats()
    cf = get_cf_stats()
    unfinished = _extract_unfinished_tasks(today_str)
    xp_7d = _xp_earned_7d()

    puzzles_7d = sum(1 for r in puzzle_rows if int(r.get("timestamp") or 0) >= cutoff_ts)

    ritual_block = dict(digest.get("ritual") or {})
    ritual_block["current_streak"] = max(
        int(ritual_block.get("current_streak") or 0),
        int(habit_status.get("streak") or 0),
    )
    digest["ritual"] = ritual_block

    runs = int(typing.get("totalRuns") or 0)
    avg_wpm = (
        round(float(typing.get("totalWpmSum") or 0) / runs, 1)
        if runs > 0
        else 0.0
    )

    digest["is_sunday"] = now.weekday() == 6
    digest["hours_by_course"] = hours_by_course
    digest["habits"] = {
        "active_mode": habit_status.get("active_mode", "contest"),
        "mode_name": habit_status.get("mode_name", "Contest Prep Mode"),
        "streak": int(habit_status.get("streak") or 0),
        "completed_today": bool(habit_status.get("completed")),
        "count": int(habit_status.get("count") or 0),
        "total": int(habit_status.get("total") or 0),
    }
    digest["solved_problems"] = {
        "puzzles_reviewed_7d": puzzles_7d,
        "puzzles_mastered_total": len(puzzle_rows),
        "puzzles_due_now": int(puzzles_due.get("due_count") or 0),
        "typing_runs": runs,
        "typing_best_wpm": round(float(typing.get("bestWpm") or 0), 1),
        "typing_avg_wpm": avg_wpm,
        "cf_total_solved": int(cf.get("total_solved") or 0) if isinstance(cf, dict) else 0,
        "cf_recent_7d": len(cf.get("recent_solved", [])) if isinstance(cf, dict) else 0,
        "xp_7d": xp_7d,
    }
    digest["unfinished_tasks"] = unfinished
    return digest


def _compute_rolled_due_string(
    existing_due: str,
    shift_days: int,
    target_date: Optional[str],
    today_d: date,
) -> str:
    raw = str(existing_due or "").strip()
    time_suffix = ""
    m_time = re.search(r"(?:T|\s+)(\d{2}:\d{2})$", raw)
    if m_time:
        time_suffix = f" {m_time.group(1)}"

    if target_date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", target_date.strip()):
        return f"{target_date.strip()}{time_suffix}"

    parsed_dt, _ = parse_schedule_datetime_ist(raw)
    if parsed_dt is not None:
        base_d = parsed_dt.date()
        if base_d < today_d - timedelta(days=6):
            base_d = today_d
    else:
        base_d = today_d

    shifted = base_d + timedelta(days=shift_days)
    return f"{shifted.strftime('%Y-%m-%d')}{time_suffix}"


def rollover_unfinished_tasks(
    deadline_ids: List[str],
    *,
    shift_days: int = 7,
    target_date: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Roll selected incomplete deadlines forward (default +7 days) in PostgreSQL `deadlines`
    AND dual-sync their corresponding `timetable_events` calendar slots.
    """
    clamped_shift = max(1, min(30, int(shift_days or 7)))
    today_d = now_ist().date()
    wanted = {str(x).strip() for x in (deadline_ids or []) if str(x).strip()}
    if not wanted:
        return {"updated": [], "count": 0, "review": build_sunday_review()}

    deadlines = {d["id"]: d for d in load_deadlines()}
    updated_items: List[Dict[str, Any]] = []

    for dl_id in wanted:
        existing = deadlines.get(dl_id)
        if not existing or existing.get("completed"):
            continue
        new_due = _compute_rolled_due_string(
            existing.get("due_date", ""),
            clamped_shift,
            target_date,
            today_d,
        )
        updated = update_deadline(dl_id, due_date=new_due)
        if not updated:
            continue
        calendar_ev = upsert_timetable_event_from_due(
            event_id=f"tt-dl-{dl_id}",
            title=updated.get("title") or existing.get("title") or "Task",
            due_raw=new_due,
            course_code=updated.get("course") or None,
            category="deadline",
        )
        updated_items.append(
            {
                "deadline": updated,
                "calendar_synced": calendar_ev is not None,
            }
        )

    return {
        "updated": updated_items,
        "count": len(updated_items),
        "review": build_sunday_review(),
    }
