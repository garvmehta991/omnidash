"""
OmniDash v2 7-Day Interactive Weekly Timetable Router (M3a).
Persists weekly and one-off schedule events in PostgreSQL `timetable_events`,
detects overlapping slot conflicts, and preserves legacy 5x10 grid fields for
backward compatibility with existing War Room and endpoint consumers.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
import re
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from v2.backend.core.timeutil import IST, now_ist
from v2.backend.db.engine import get_db
from v2.backend.db.models import TimetableEvent
from v2.backend.models.timetable import DAYS, TIME_SLOTS, get_full_timetable

router = APIRouter(prefix="/api/v2", tags=["timetable"])

VALID_TIMETABLE_CATEGORIES = frozenset(
    {
        "lecture",
        "tutorial",
        "lab",
        "practical",
        "study",
        "contest",
        "exam",
        "deadline",
        "focus",
        "personal",
        "ritual",
        "other",
    }
)

CATEGORY_DEFAULT_COLORS: Dict[str, str] = {
    "lecture": "#58a6ff",
    "tutorial": "#79c0ff",
    "lab": "#a371f7",
    "practical": "#a371f7",
    "study": "#00ff88",
    "contest": "#f0883e",
    "exam": "#f85149",
    "deadline": "#f85149",
    "focus": "#3fb950",
    "personal": "#d2a8ff",
    "ritual": "#e3b341",
    "other": "#8b949e",
}


def _parse_optional_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            return None
        try:
            return date.fromisoformat(cleaned)
        except ValueError as exc:
            raise ValueError("event_date must be YYYY-MM-DD") from exc
    raise ValueError("event_date must be YYYY-MM-DD")


def _validate_time_bounds(start_minutes: int, end_minutes: int) -> None:
    if start_minutes < 0 or start_minutes >= 1440:
        raise HTTPException(
            status_code=422,
            detail="start_minutes must satisfy 0 <= start_minutes < 1440",
        )
    if end_minutes <= start_minutes or end_minutes > 1440:
        raise HTTPException(
            status_code=422,
            detail="end_minutes must satisfy start_minutes < end_minutes <= 1440",
        )


def _validate_category(raw: Optional[str], *, default: str = "study") -> str:
    cleaned = (raw if raw is not None else default).strip().lower()
    if cleaned not in VALID_TIMETABLE_CATEGORIES:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Invalid category {raw!r}; expected one of "
                f"{sorted(VALID_TIMETABLE_CATEGORIES)}"
            ),
        )
    return cleaned


def _validate_day_of_week(day: Optional[int]) -> Optional[int]:
    if day is None:
        return None
    if day < 0 or day > 6:
        raise HTTPException(
            status_code=422,
            detail="day_of_week must be between 0 (Monday) and 6 (Sunday)",
        )
    return day


_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def _validate_color(raw: Optional[str], category: str) -> str:
    if raw is None or not raw.strip():
        return CATEGORY_DEFAULT_COLORS.get(category, "#00ff88")
    cleaned = raw.strip()
    if not _HEX_COLOR_RE.match(cleaned):
        raise HTTPException(
            status_code=422, detail="color must be a hex value like #00ff88"
        )
    return cleaned


def _resolve_week_window(week_start: Optional[str]) -> tuple[date, date]:
    if week_start is None or not week_start.strip():
        today = now_ist().date()
        start = today - timedelta(days=today.weekday())
    else:
        try:
            start = date.fromisoformat(week_start.strip())
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail="week_start must be formatted as YYYY-MM-DD",
            ) from exc
    return start, start + timedelta(days=6)


def _effective_day(ev_day: Optional[int], ev_date: Optional[date]) -> Optional[int]:
    if ev_day is not None:
        return ev_day
    if ev_date is not None:
        return ev_date.weekday()
    return None


def _event_occurs_in_week(ev: TimetableEvent, week_start: date, week_end: date) -> bool:
    if ev.is_recurring:
        return ev.event_date is None or ev.event_date <= week_end
    if ev.event_date is not None:
        return week_start <= ev.event_date <= week_end
    return ev.day_of_week is not None


def _events_conflict(
    existing: TimetableEvent,
    *,
    start_minutes: int,
    end_minutes: int,
    day_of_week: Optional[int],
    event_date: Optional[date],
    is_recurring: bool,
    exclude_id: Optional[str] = None,
) -> bool:
    if exclude_id and existing.id == exclude_id:
        return False

    # Strict half-open interval overlap: exact boundary touch (end == start) is allowed.
    if not (existing.start_minutes < end_minutes and start_minutes < existing.end_minutes):
        return False

    if (
        not existing.is_recurring
        and not is_recurring
        and existing.event_date is not None
        and event_date is not None
    ):
        return existing.event_date == event_date

    existing_day = _effective_day(existing.day_of_week, existing.event_date)
    candidate_day = _effective_day(day_of_week, event_date)
    if existing_day is None or candidate_day is None or existing_day != candidate_day:
        return False

    if existing.is_recurring and existing.event_date is not None and event_date is not None:
        if not is_recurring and event_date < existing.event_date:
            return False
    if is_recurring and event_date is not None and existing.event_date is not None:
        if not existing.is_recurring and existing.event_date < event_date:
            return False

    return True


def _serialize_conflict(ev: TimetableEvent) -> Dict[str, Any]:
    return {
        "id": ev.id,
        "title": ev.title,
        "course_code": ev.course_code,
        "category": ev.category,
        "day_of_week": _effective_day(ev.day_of_week, ev.event_date),
        "event_date": ev.event_date.isoformat() if ev.event_date else None,
        "start_minutes": ev.start_minutes,
        "end_minutes": ev.end_minutes,
        "is_recurring": bool(ev.is_recurring),
    }


def _serialize_event(
    ev: TimetableEvent,
    *,
    conflict_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    ids = conflict_ids or []
    return {
        "id": ev.id,
        "title": ev.title,
        "course_code": ev.course_code,
        "category": ev.category,
        "color": ev.color,
        "day_of_week": _effective_day(ev.day_of_week, ev.event_date),
        "event_date": ev.event_date.isoformat() if ev.event_date else None,
        "start_minutes": ev.start_minutes,
        "end_minutes": ev.end_minutes,
        "is_recurring": bool(ev.is_recurring),
        "recurrence_rule": ev.recurrence_rule,
        "location": ev.location,
        "instructor": ev.instructor,
        "notes": ev.notes,
        "has_conflict": bool(ids),
        "conflict_ids": ids,
        "created_at": ev.created_at.isoformat() if ev.created_at else None,
        "updated_at": ev.updated_at.isoformat() if ev.updated_at else None,
    }


def _find_conflicts(
    all_events: List[TimetableEvent],
    *,
    start_minutes: int,
    end_minutes: int,
    day_of_week: Optional[int],
    event_date: Optional[date],
    is_recurring: bool,
    exclude_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    return [
        _serialize_conflict(ev)
        for ev in all_events
        if _events_conflict(
            ev,
            start_minutes=start_minutes,
            end_minutes=end_minutes,
            day_of_week=day_of_week,
            event_date=event_date,
            is_recurring=is_recurring,
            exclude_id=exclude_id,
        )
    ]


class TimetableEventCreate(BaseModel):
    title: str
    course_code: Optional[str] = None
    category: str = "study"
    color: Optional[str] = None
    day_of_week: Optional[int] = None
    event_date: Optional[date] = None
    start_minutes: int
    end_minutes: int
    is_recurring: bool = False
    recurrence_rule: Optional[str] = None
    location: Optional[str] = None
    instructor: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("event_date", mode="before")
    @classmethod
    def _parse_event_date(cls, value: Any) -> Optional[date]:
        return _parse_optional_date(value)


class TimetableEventPatch(BaseModel):
    title: Optional[str] = None
    course_code: Optional[str] = None
    category: Optional[str] = None
    color: Optional[str] = None
    day_of_week: Optional[int] = None
    event_date: Optional[date] = None
    start_minutes: Optional[int] = None
    end_minutes: Optional[int] = None
    is_recurring: Optional[bool] = None
    recurrence_rule: Optional[str] = None
    location: Optional[str] = None
    instructor: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("event_date", mode="before")
    @classmethod
    def _parse_event_date(cls, value: Any) -> Optional[date]:
        return _parse_optional_date(value)


class ConflictCheckPayload(BaseModel):
    day_of_week: Optional[int] = None
    event_date: Optional[date] = None
    start_minutes: int
    end_minutes: int
    is_recurring: bool = False
    exclude_id: Optional[str] = Field(default=None)
    event_id: Optional[str] = Field(default=None)

    @field_validator("event_date", mode="before")
    @classmethod
    def _parse_event_date(cls, value: Any) -> Optional[date]:
        return _parse_optional_date(value)


def _legacy_slot_snapshot() -> Dict[str, Any]:
    grid = get_full_timetable()
    now = now_ist()
    current_minutes = now.hour * 60 + now.minute
    current_day = now.strftime("%A")

    active_slot_id = None
    next_slot_id = None
    for slot in TIME_SLOTS:
        start = slot["start_minutes"]
        end = slot["end_minutes"]
        if start <= current_minutes < end:
            active_slot_id = slot["slot_id"]
        elif current_minutes < start and next_slot_id is None:
            next_slot_id = slot["slot_id"]

    return {
        "days": DAYS,
        "time_slots": TIME_SLOTS,
        "grid": grid,
        "active_day": current_day,
        "active_slot_id": active_slot_id,
        "next_slot_id": next_slot_id,
        "is_weekend": current_day in ("Saturday", "Sunday"),
    }


def _annotate_week_events(events: List[TimetableEvent]) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    conflict_map: Dict[str, List[str]] = {ev.id: [] for ev in events}
    conflict_pairs: List[Dict[str, Any]] = []

    for i, ev_a in enumerate(events):
        for ev_b in events[i + 1 :]:
            if _events_conflict(
                ev_a,
                start_minutes=ev_b.start_minutes,
                end_minutes=ev_b.end_minutes,
                day_of_week=ev_b.day_of_week,
                event_date=ev_b.event_date,
                is_recurring=bool(ev_b.is_recurring),
                exclude_id=ev_b.id,
            ):
                conflict_map[ev_a.id].append(ev_b.id)
                conflict_map[ev_b.id].append(ev_a.id)
                conflict_pairs.append(
                    {
                        "event_a_id": ev_a.id,
                        "event_b_id": ev_b.id,
                        "day_of_week": _effective_day(ev_a.day_of_week, ev_a.event_date),
                        "titles": [ev_a.title, ev_b.title],
                    }
                )

    serialized = [
        _serialize_event(ev, conflict_ids=conflict_map.get(ev.id, []))
        for ev in events
    ]
    return serialized, conflict_pairs


@router.get("/timetable")
async def api_get_timetable(
    week_start: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    """Return 7-day PostgreSQL timetable events for the requested week plus legacy 5x10 grid."""
    week_start_date, week_end_date = _resolve_week_window(week_start)

    result = await db.execute(
        select(TimetableEvent).order_by(
            TimetableEvent.day_of_week.asc().nullslast(),
            TimetableEvent.start_minutes.asc(),
            TimetableEvent.created_at.asc(),
        )
    )
    all_events = list(result.scalars().all())
    week_events = [
        ev for ev in all_events if _event_occurs_in_week(ev, week_start_date, week_end_date)
    ]

    serialized_events, week_conflicts = _annotate_week_events(week_events)
    legacy = await asyncio.to_thread(_legacy_slot_snapshot)

    return {
        "status": "success",
        "week_start": week_start_date.isoformat(),
        "week_end": week_end_date.isoformat(),
        "events": serialized_events,
        "count": len(serialized_events),
        "conflicts": week_conflicts,
        **legacy,
    }


@router.get("/timetable/events")
async def api_list_timetable_events(
    week_start: Optional[str] = Query(default=None),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    day_of_week: Optional[int] = Query(default=None, ge=0, le=6),
    category: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    """List timetable events, optionally filtered by date range, week_start, day_of_week, or category."""
    stmt = select(TimetableEvent).order_by(
        TimetableEvent.day_of_week.asc().nullslast(),
        TimetableEvent.start_minutes.asc(),
        TimetableEvent.created_at.asc(),
    )
    result = await db.execute(stmt)
    events = list(result.scalars().all())

    week_start_str: Optional[str] = None
    week_end_str: Optional[str] = None
    if (start_date is not None and start_date.strip()) or (end_date is not None and end_date.strip()):
        try:
            rs = date.fromisoformat(start_date.strip()) if start_date and start_date.strip() else now_ist().date()
            re_dt = date.fromisoformat(end_date.strip()) if end_date and end_date.strip() else rs + timedelta(days=34)
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail="start_date and end_date must be formatted as YYYY-MM-DD",
            ) from exc
        if re_dt < rs:
            raise HTTPException(status_code=422, detail="end_date must be >= start_date")
        week_start_str = rs.isoformat()
        week_end_str = re_dt.isoformat()
        events = [ev for ev in events if _event_occurs_in_week(ev, rs, re_dt)]
    elif week_start is not None and week_start.strip():
        ws, we = _resolve_week_window(week_start)
        week_start_str = ws.isoformat()
        week_end_str = we.isoformat()
        events = [ev for ev in events if _event_occurs_in_week(ev, ws, we)]

    if day_of_week is not None:
        events = [
            ev
            for ev in events
            if _effective_day(ev.day_of_week, ev.event_date) == day_of_week
        ]

    if category is not None and category.strip():
        cat = _validate_category(category)
        events = [ev for ev in events if (ev.category or "").lower() == cat]

    serialized_events, week_conflicts = _annotate_week_events(events)
    return {
        "status": "success",
        "week_start": week_start_str,
        "week_end": week_end_str,
        "events": serialized_events,
        "count": len(serialized_events),
        "conflicts": week_conflicts,
    }


@router.post("/timetable/events", status_code=201)
async def api_create_timetable_event(
    payload: TimetableEventCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a timetable event in PostgreSQL and return any overlap warnings."""
    title = (payload.title or "").strip()
    if not title:
        raise HTTPException(status_code=422, detail="Title is required")
    if len(title) > 500:
        raise HTTPException(status_code=422, detail="Title must be at most 500 characters")

    _validate_time_bounds(payload.start_minutes, payload.end_minutes)
    category = _validate_category(payload.category)
    color = _validate_color(payload.color, category)

    day_of_week = _validate_day_of_week(payload.day_of_week)
    if day_of_week is None and payload.event_date is not None:
        day_of_week = payload.event_date.weekday()
    if day_of_week is None and payload.event_date is None:
        raise HTTPException(
            status_code=422,
            detail="Either day_of_week or event_date is required",
        )

    existing_res = await db.execute(select(TimetableEvent))
    existing_events = list(existing_res.scalars().all())
    conflicts = _find_conflicts(
        existing_events,
        start_minutes=payload.start_minutes,
        end_minutes=payload.end_minutes,
        day_of_week=day_of_week,
        event_date=payload.event_date,
        is_recurring=bool(payload.is_recurring),
    )

    now_dt = datetime.now(IST)
    recurrence_rule = payload.recurrence_rule
    if payload.is_recurring and not recurrence_rule:
        recurrence_rule = "WEEKLY"

    event = TimetableEvent(
        id=f"tt-{uuid.uuid4().hex[:12]}",
        title=title,
        course_code=payload.course_code.strip() if payload.course_code else None,
        category=category,
        color=color,
        day_of_week=day_of_week,
        event_date=payload.event_date,
        start_minutes=payload.start_minutes,
        end_minutes=payload.end_minutes,
        is_recurring=bool(payload.is_recurring),
        recurrence_rule=recurrence_rule,
        location=payload.location.strip() if payload.location else None,
        instructor=payload.instructor.strip() if payload.instructor else None,
        notes=payload.notes.strip() if payload.notes else None,
        created_at=now_dt,
        updated_at=now_dt,
    )
    db.add(event)
    await db.flush()
    await db.refresh(event)

    conflict_ids = [c["id"] for c in conflicts]
    return {
        "status": "success",
        "event": _serialize_event(event, conflict_ids=conflict_ids),
        "has_conflict": bool(conflicts),
        "conflicts": conflicts,
        "warnings": [f"Overlaps with {c['title']}" for c in conflicts],
    }


@router.patch("/timetable/events/{event_id}")
@router.put("/timetable/events/{event_id}")
async def api_update_timetable_event(
    event_id: str,
    payload: TimetableEventPatch,
    db: AsyncSession = Depends(get_db),
):
    """Update an existing timetable event in PostgreSQL with full boundary validation."""
    res = await db.execute(
        select(TimetableEvent).where(TimetableEvent.id == event_id)
    )
    event = res.scalar_one_or_none()
    if event is None:
        raise HTTPException(status_code=404, detail="Timetable event not found")

    updates = payload.model_dump(exclude_unset=True)

    new_title = event.title
    if "title" in updates:
        cleaned_title = (updates["title"] or "").strip()
        if not cleaned_title:
            raise HTTPException(status_code=422, detail="Title cannot be empty")
        if len(cleaned_title) > 500:
            raise HTTPException(status_code=422, detail="Title must be at most 500 characters")
        new_title = cleaned_title

    new_category = event.category
    if "category" in updates:
        new_category = _validate_category(updates["category"])

    new_color = event.color
    if "color" in updates:
        new_color = _validate_color(updates["color"], new_category)

    new_start = event.start_minutes
    new_end = event.end_minutes
    if "start_minutes" in updates:
        if updates["start_minutes"] is None:
            raise HTTPException(status_code=422, detail="start_minutes cannot be null")
        new_start = int(updates["start_minutes"])
    if "end_minutes" in updates:
        if updates["end_minutes"] is None:
            raise HTTPException(status_code=422, detail="end_minutes cannot be null")
        new_end = int(updates["end_minutes"])
    _validate_time_bounds(new_start, new_end)

    old_day = _effective_day(event.day_of_week, event.event_date)
    new_day = event.day_of_week
    new_date = event.event_date

    if "day_of_week" in updates:
        new_day = _validate_day_of_week(updates["day_of_week"])
    if "event_date" in updates:
        new_date = updates["event_date"]

    if "day_of_week" in updates and "event_date" not in updates:
        if new_day is not None and old_day is not None and new_date is not None:
            new_date = new_date + timedelta(days=(new_day - old_day))
    elif "event_date" in updates and "day_of_week" not in updates:
        if new_date is not None:
            new_day = new_date.weekday()

    if new_day is None and new_date is not None:
        new_day = new_date.weekday()
    if new_day is None and new_date is None:
        raise HTTPException(
            status_code=422,
            detail="Either day_of_week or event_date is required",
        )

    new_is_recurring = bool(
        updates["is_recurring"] if "is_recurring" in updates else event.is_recurring
    )
    new_rule = (
        updates["recurrence_rule"]
        if "recurrence_rule" in updates
        else event.recurrence_rule
    )
    if new_is_recurring and not new_rule:
        new_rule = "WEEKLY"

    event.title = new_title
    event.category = new_category
    event.color = new_color
    event.start_minutes = new_start
    event.end_minutes = new_end
    event.day_of_week = new_day
    event.event_date = new_date
    event.is_recurring = new_is_recurring
    event.recurrence_rule = new_rule

    if "course_code" in updates:
        event.course_code = updates["course_code"].strip() if updates["course_code"] else None
    if "location" in updates:
        event.location = updates["location"].strip() if updates["location"] else None
    if "instructor" in updates:
        event.instructor = updates["instructor"].strip() if updates["instructor"] else None
    if "notes" in updates:
        event.notes = updates["notes"].strip() if updates["notes"] else None
    event.updated_at = datetime.now(IST)

    await db.flush()
    await db.refresh(event)

    existing_res = await db.execute(select(TimetableEvent))
    existing_events = list(existing_res.scalars().all())
    conflicts = _find_conflicts(
        existing_events,
        start_minutes=event.start_minutes,
        end_minutes=event.end_minutes,
        day_of_week=event.day_of_week,
        event_date=event.event_date,
        is_recurring=bool(event.is_recurring),
        exclude_id=event.id,
    )
    conflict_ids = [c["id"] for c in conflicts]

    return {
        "status": "success",
        "event": _serialize_event(event, conflict_ids=conflict_ids),
        "has_conflict": bool(conflicts),
        "conflicts": conflicts,
        "warnings": [f"Overlaps with {c['title']}" for c in conflicts],
    }


@router.delete("/timetable/events/{event_id}")
async def api_delete_timetable_event(
    event_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Delete a timetable event from PostgreSQL."""
    res = await db.execute(
        select(TimetableEvent).where(TimetableEvent.id == event_id)
    )
    event = res.scalar_one_or_none()
    if event is None:
        raise HTTPException(status_code=404, detail="Timetable event not found")
    await db.delete(event)
    return {"status": "success", "deleted": event_id}


@router.post("/timetable/check-conflict")
async def api_check_timetable_conflict(
    payload: ConflictCheckPayload,
    db: AsyncSession = Depends(get_db),
):
    """Check whether a candidate time slot overlaps with existing timetable events."""
    _validate_time_bounds(payload.start_minutes, payload.end_minutes)
    day_of_week = _validate_day_of_week(payload.day_of_week)
    if day_of_week is None and payload.event_date is not None:
        day_of_week = payload.event_date.weekday()
    if day_of_week is None and payload.event_date is None:
        raise HTTPException(
            status_code=422,
            detail="Either day_of_week or event_date is required",
        )

    exclude_id = payload.exclude_id or payload.event_id
    res = await db.execute(select(TimetableEvent))
    all_events = list(res.scalars().all())
    conflicts = _find_conflicts(
        all_events,
        start_minutes=payload.start_minutes,
        end_minutes=payload.end_minutes,
        day_of_week=day_of_week,
        event_date=payload.event_date,
        is_recurring=bool(payload.is_recurring),
        exclude_id=exclude_id,
    )

    return {
        "status": "success",
        "has_conflict": bool(conflicts),
        "conflicts": conflicts,
    }
