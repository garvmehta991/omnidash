"""
OmniDash v2 Academic & Schedule Router.
Provides Course directory, Deadline Matrix CRUD, Timetable Slot Progression,
Daily Ritual commitments, and authenticated RFC 5545 Calendar synchronization.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel

from v2.backend.core.config import get_settings
from v2.backend.core.security import verify_calendar_token
from v2.backend.core.timeutil import now_ist_iso
from v2.backend.services.calendar import generate_calendar_ics
from v2.backend.services.config import (
    create_deadline,
    delete_course,
    delete_deadline,
    load_courses,
    load_deadlines,
    toggle_deadline,
    update_deadline,
    upsert_course,
)
from v2.backend.services.db import db_get_ritual_status, db_save_ritual_status
from v2.backend.services.gamification import VALID_RITUAL_ITEMS
from v2.backend.services.schedule_sync import (
    deterministic_event_id,
    upsert_timetable_event_from_due,
)

router = APIRouter(tags=["academic"])


def _validate_safe_course_url(raw_url: str) -> str:
    cleaned = (raw_url or "").strip()
    if not cleaned:
        return ""
    if cleaned.startswith("//") or cleaned.startswith("/\\"):
        raise HTTPException(
            status_code=400,
            detail="Protocol-relative course URLs are not allowed",
        )
    if cleaned.startswith("/"):
        return cleaned
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise HTTPException(
            status_code=400,
            detail="Course URL must use http://, https://, or a relative path",
        )
    return cleaned


class CoursePayload(BaseModel):
    code: str
    name: str
    url: str = ""


class CoursePatchPayload(BaseModel):
    name: Optional[str] = None
    url: Optional[str] = None


class DeadlineCreatePayload(BaseModel):
    id: Optional[str] = None
    course: str = ""
    title: str
    due: Optional[str] = None
    due_date: Optional[str] = None
    due_time: Optional[str] = None
    type: Optional[str] = "assignment"
    completed: Optional[bool] = False
    add_to_calendar: bool = False
    duration_minutes: Optional[int] = None
    calendar_category: Optional[str] = None
    event_url: Optional[str] = None


class DeadlineUpdatePayload(BaseModel):
    title: Optional[str] = None
    course: Optional[str] = None
    due_date: Optional[str] = None
    due: Optional[str] = None
    completed: Optional[bool] = None


@router.get("/api/v2/courses")
async def api_get_courses():
    courses = await asyncio.to_thread(load_courses)
    return {"status": "success", "courses": courses}


@router.post("/api/v2/courses")
async def api_save_course(payload: CoursePayload):
    safe_url = _validate_safe_course_url(payload.url)
    code = payload.code.strip()
    name = payload.name.strip()
    if not code or not name:
        raise HTTPException(status_code=400, detail="Course code and name are required")
    await asyncio.to_thread(upsert_course, code, name, safe_url)
    courses = await asyncio.to_thread(load_courses)
    return {"status": "success", "courses": courses}


@router.patch("/api/v2/courses/{code}")
@router.put("/api/v2/courses/{code}")
async def api_update_course(code: str, payload: CoursePatchPayload):
    courses = await asyncio.to_thread(load_courses)
    existing = courses.get(code)
    if existing is None:
        raise HTTPException(status_code=404, detail="Course not found")
    name = (payload.name if payload.name is not None else existing.get("name", code)).strip()
    if not name:
        raise HTTPException(status_code=422, detail="Course name cannot be empty")
    raw_url = payload.url if payload.url is not None else existing.get("url", "")
    safe_url = _validate_safe_course_url(raw_url)
    course = await asyncio.to_thread(upsert_course, code, name, safe_url)
    updated_courses = await asyncio.to_thread(load_courses)
    return {"status": "success", "course": course, "courses": updated_courses}


@router.delete("/api/v2/courses/{code}")
async def api_delete_course(code: str):
    ok = await asyncio.to_thread(delete_course, code)
    if not ok:
        raise HTTPException(status_code=404, detail="Course not found or delete failed")
    return {"status": "success"}


@router.get("/api/v2/deadlines")
async def api_get_deadlines():
    deadlines = await asyncio.to_thread(load_deadlines)
    return {"status": "success", "deadlines": deadlines}


@router.post("/api/v2/deadlines")
async def api_create_deadline(payload: DeadlineCreatePayload):
    title = (payload.title or "").strip()
    if not title:
        raise HTTPException(status_code=422, detail="Deadline title is required")
    course = (payload.course or "").strip()
    due_date = (payload.due_date or payload.due or "").strip() or now_ist_iso()
    dl_type = (payload.type or "assignment").strip().lower()
    should_add_calendar = bool(payload.add_to_calendar or dl_type == "contest")

    created: Optional[Dict[str, Any]] = None
    if dl_type == "contest":
        existing_deadlines = await asyncio.to_thread(load_deadlines)
        for existing in existing_deadlines:
            if (
                not existing.get("completed")
                and (existing.get("title") or "").strip().lower() == title.lower()
                and (existing.get("course") or "").strip().lower() == course.lower()
                and (existing.get("due_date") or "").strip() == due_date
            ):
                created = existing
                break

    if created is None:
        dl_id = (payload.id or "").strip() or f"dl-{uuid.uuid4().hex[:12]}"
        created = await asyncio.to_thread(
            create_deadline,
            dl_id,
            title,
            course,
            due_date,
            bool(payload.completed),
        )

    calendar_event: Optional[Dict[str, Any]] = None
    if should_add_calendar:
        cal_cat = (payload.calendar_category or ("contest" if dl_type == "contest" else "deadline")).strip().lower()
        ev_id = (
            deterministic_event_id("tt-cnt", f"{course}:{title}:{due_date}")
            if dl_type == "contest"
            else f"tt-dl-{created['id']}"
        )
        notes = (payload.event_url or "").strip() or None
        calendar_event = await asyncio.to_thread(
            upsert_timetable_event_from_due,
            event_id=ev_id,
            title=title,
            due_raw=due_date,
            course_code=course or None,
            category=cal_cat,
            duration_minutes=payload.duration_minutes,
            notes=notes,
        )

    return {"status": "success", "deadline": created, "calendar_event": calendar_event}


@router.patch("/api/v2/deadlines/{dl_id}")
@router.put("/api/v2/deadlines/{dl_id}")
async def api_update_deadline(dl_id: str, payload: DeadlineUpdatePayload):
    clean_title = None
    if payload.title is not None:
        clean_title = payload.title.strip()
        if not clean_title:
            raise HTTPException(status_code=422, detail="Deadline title cannot be empty")
    due_val = payload.due_date if payload.due_date is not None else payload.due
    updated = await asyncio.to_thread(
        update_deadline,
        dl_id,
        title=clean_title,
        course=payload.course.strip() if payload.course is not None else None,
        due_date=due_val.strip() if due_val is not None else None,
        completed=payload.completed,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Deadline not found")
    return {"status": "success", "deadline": updated}


@router.post("/api/v2/deadlines/{dl_id}/toggle")
async def api_toggle_deadline(dl_id: str):
    updated = await asyncio.to_thread(toggle_deadline, dl_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Deadline not found")
    return {"status": "success", "deadline": updated}


@router.delete("/api/v2/deadlines/{dl_id}")
async def api_delete_deadline(dl_id: str):
    ok = await asyncio.to_thread(delete_deadline, dl_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Deadline not found")
    return {"status": "success"}


@router.get("/calendar.ics")
async def api_get_calendar_feed(
    request: Request,
    token: Optional[str] = Query(default=None),
):
    """RFC 5545 ICS schedule feed, enforcing `CALENDAR_FEED_TOKEN` whenever configured."""
    expected_token = (get_settings().CALENDAR_FEED_TOKEN or "").strip()
    if expected_token:
        supplied = token or request.headers.get("X-Calendar-Token")
        if not supplied:
            auth_hdr = request.headers.get("Authorization", "")
            if auth_hdr.lower().startswith("bearer "):
                supplied = auth_hdr[7:].strip()
        if not verify_calendar_token(supplied, expected=expected_token, allow_unconfigured=False):
            raise HTTPException(status_code=401, detail="Invalid or missing calendar feed token")

    feed = await asyncio.to_thread(generate_calendar_ics)
    return Response(
        content=feed,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="omnidash_schedule.ics"'},
    )


class RitualTogglePayload(BaseModel):
    item: str
    date: Optional[str] = None


@router.get("/api/v2/ritual")
async def api_get_ritual(date: Optional[str] = None):
    status = await asyncio.to_thread(db_get_ritual_status, date)
    return {"status": "success", "data": status}


@router.post("/api/v2/ritual/toggle")
async def api_toggle_ritual(payload: RitualTogglePayload):
    item = (payload.item or "").strip().lower()
    if item not in VALID_RITUAL_ITEMS:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid ritual item {payload.item!r}; expected one of {sorted(VALID_RITUAL_ITEMS)}",
        )

    status = await asyncio.to_thread(db_get_ritual_status, payload.date)
    commitments: Dict[str, Any] = status.get("commitments") or {}
    current_val = bool(commitments.get(item, False))
    new_val = not current_val

    updated = await asyncio.to_thread(
        db_save_ritual_status,
        target_date=payload.date,
        math=new_val if item == "math" else bool(commitments.get("math", False)),
        prob=new_val if item == "prob" else bool(commitments.get("prob", False)),
        cp=new_val if item == "cp" else bool(commitments.get("cp", False)),
        course=new_val if item == "course" else bool(commitments.get("course", False)),
    )
    return {"status": "success", "data": updated}
