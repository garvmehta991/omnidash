"""
Schedule Synchronization Helpers for OmniDash v2.
Bridges Deadlines, Contests, and Inbox candidates directly into PostgreSQL
`timetable_events` so items added to Tasks also appear on the Weekly Schedule.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
import logging
import re
from typing import Any, Dict, Optional, Tuple

from sqlalchemy.dialects.postgresql import insert as pg_insert

from v2.backend.core.timeutil import IST, now_ist
from v2.backend.db.engine import run_sync_db
from v2.backend.db.models import TimetableEvent
from v2.backend.services.capture import _parse_due_date_time

logger = logging.getLogger("omnidash.v2.schedule_sync")

_CATEGORY_COLORS: Dict[str, str] = {
    "lecture": "#58a6ff",
    "tutorial": "#9d4edd",
    "lab": "#00ff88",
    "practical": "#00ff88",
    "study": "#6ea8fe",
    "contest": "#eab308",
    "exam": "#f85149",
    "deadline": "#f85149",
    "focus": "#3fb950",
    "personal": "#a8dab5",
    "ritual": "#c77dff",
    "other": "#9aa1ab",
}


def parse_schedule_datetime_ist(raw: Optional[str]) -> Tuple[Optional[datetime], bool]:
    """
    Parses an ISO timestamp, YYYY-MM-DD[ HH:MM], or natural-language due phrase
    into `(ist_datetime, is_date_only)`. Returns `(None, False)` if unparseable.
    """
    if not raw or not str(raw).strip():
        return None, False

    val = str(raw).strip()

    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", val):
        try:
            d = date.fromisoformat(val)
            return datetime(d.year, d.month, d.day, 23, 59, tzinfo=IST), True
        except ValueError:
            return None, False

    iso_cand = val.replace("Z", "+00:00")
    if " " in iso_cand and "T" not in iso_cand and re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}", iso_cand):
        iso_cand = iso_cand.replace(" ", "T", 1)

    try:
        dt = datetime.fromisoformat(iso_cand)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        else:
            dt = dt.astimezone(IST)
        return dt, False
    except ValueError:
        pass

    parsed_nlp, _ = _parse_due_date_time(val, base_dt=now_ist())
    if parsed_nlp:
        try:
            dt = datetime.strptime(parsed_nlp, "%Y-%m-%d %H:%M").replace(tzinfo=IST)
            return dt, False
        except ValueError:
            pass

    return None, False


def _serialize_tt_row(ev: TimetableEvent) -> Dict[str, Any]:
    return {
        "id": ev.id,
        "title": ev.title,
        "course_code": ev.course_code,
        "category": ev.category,
        "color": ev.color,
        "day_of_week": ev.day_of_week,
        "event_date": ev.event_date.isoformat() if ev.event_date else None,
        "start_minutes": ev.start_minutes,
        "end_minutes": ev.end_minutes,
        "is_recurring": bool(ev.is_recurring),
        "location": ev.location,
        "notes": ev.notes,
    }


def upsert_timetable_event_from_due(
    *,
    event_id: str,
    title: str,
    due_raw: Optional[str],
    course_code: Optional[str] = None,
    category: str = "deadline",
    duration_minutes: Optional[int] = None,
    location: Optional[str] = None,
    notes: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Creates or updates a non-recurring `TimetableEvent` in PostgreSQL from a due timestamp.
    Returns serialized event dict, or `None` if `due_raw` has no parseable date.
    """
    clean_title = (title or "").strip()[:500]
    if not clean_title:
        return None

    dt_ist, is_date_only = parse_schedule_datetime_ist(due_raw)
    if dt_ist is None:
        return None

    cat = (category or "deadline").strip().lower()
    if cat not in _CATEGORY_COLORS:
        cat = "other"
    color = _CATEGORY_COLORS.get(cat, "#f85149")

    raw_start = dt_ist.hour * 60 + dt_ist.minute
    spans_midnight = False
    next_day_end = 0
    if (is_date_only or raw_start == 23 * 60 + 59) and duration_minutes is None and cat != "contest":
        # Render end-of-day deadlines cleanly as a 23:00-23:59 block on the weekly grid.
        start_mins = 23 * 60
        end_mins = 23 * 60 + 59
    else:
        default_dur = 120 if cat == "contest" else 60
        dur = max(15, min(720, int(duration_minutes or default_dur)))
        start_mins = max(0, min(1439, raw_start))
        total_end = start_mins + dur
        if total_end > 1440:
            end_mins = 1440
            spans_midnight = True
            next_day_end = min(1440, total_end - 1440)
        else:
            end_mins = total_end
        if end_mins <= start_mins:
            end_mins = min(1440, start_mins + 1)

    ev_date = dt_ist.date()
    day_idx = ev_date.weekday()
    now_dt = datetime.now(IST)
    clean_course = (course_code or "").strip() or None
    clean_notes = (notes or "").strip() or None
    clean_loc = (location or "").strip() or None
    d2_id = f"{event_id}-d2"

    def _upsert_slot(
        session,
        *,
        slot_id: str,
        slot_title: str,
        slot_date: date,
        slot_day_idx: int,
        slot_start: int,
        slot_end: int,
    ) -> None:
        stmt = (
            pg_insert(TimetableEvent)
            .values(
                id=slot_id,
                title=slot_title,
                course_code=clean_course,
                category=cat,
                color=color,
                day_of_week=slot_day_idx,
                event_date=slot_date,
                start_minutes=slot_start,
                end_minutes=slot_end,
                is_recurring=False,
                recurrence_rule=None,
                location=clean_loc,
                instructor=None,
                notes=clean_notes,
                created_at=now_dt,
                updated_at=now_dt,
            )
            .on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "title": slot_title,
                    "course_code": clean_course,
                    "category": cat,
                    "color": color,
                    "day_of_week": slot_day_idx,
                    "event_date": slot_date,
                    "start_minutes": slot_start,
                    "end_minutes": slot_end,
                    "location": clean_loc,
                    "notes": clean_notes,
                    "updated_at": now_dt,
                },
            )
        )
        session.execute(stmt)

    with run_sync_db() as session:
        _upsert_slot(
            session,
            slot_id=event_id,
            slot_title=clean_title,
            slot_date=ev_date,
            slot_day_idx=day_idx,
            slot_start=start_mins,
            slot_end=end_mins,
        )
        if spans_midnight and next_day_end > 0:
            next_date = ev_date + timedelta(days=1)
            _upsert_slot(
                session,
                slot_id=d2_id,
                slot_title=f"{clean_title[:492]} (cont.)",
                slot_date=next_date,
                slot_day_idx=next_date.weekday(),
                slot_start=0,
                slot_end=next_day_end,
            )
        else:
            stale_d2 = session.get(TimetableEvent, d2_id)
            if stale_d2 is not None:
                session.delete(stale_d2)
        ev_row = session.get(TimetableEvent, event_id)
        return _serialize_tt_row(ev_row) if ev_row is not None else None


def deterministic_event_id(prefix: str, seed: str) -> str:
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:14]
    return f"{prefix}-{digest}"
