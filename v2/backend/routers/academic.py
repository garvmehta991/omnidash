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
from v2.backend.services.habits import (
    get_habit_status,
    get_milestones,
    save_milestones,
    set_active_habit_mode,
    toggle_habit_item,
    update_mode_habits,
)
from v2.backend.services.rules import (
    get_course_aliases,
    get_email_triage_rules,
    reset_rules_to_defaults,
    save_course_aliases,
    save_email_triage_rules,
)
from v2.backend.services.schedule_sync import (
    deterministic_event_id,
    upsert_timetable_event_from_due,
)
from v2.backend.services.vault_workspace import (
    attach_course_vault_paths,
    set_course_vault_path,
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
    vault_path: Optional[str] = None


class CoursePatchPayload(BaseModel):
    name: Optional[str] = None
    url: Optional[str] = None
    vault_path: Optional[str] = None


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


SEMESTER_2_2_COURSES = [
    {
        "code": "BEE-102",
        "name": "Introduction to Computational Biology",
        "url": "https://drive.google.com/drive/folders/11q1soB97Frs9RTz9HL_16i319-vIKink",
        "aliases": ["bee", "compbio", "computational biology"],
    },
    {
        "code": "CSC-202",
        "name": "Theory of Computation",
        "url": "https://drive.google.com/drive/folders/11q1soB97Frs9RTz9HL_16i319-vIKink",
        "aliases": ["toc", "automata"],
    },
    {
        "code": "CSC-204",
        "name": "Operating Systems",
        "url": "https://drive.google.com/drive/folders/11q1soB97Frs9RTz9HL_16i319-vIKink",
        "aliases": ["os", "opsys"],
    },
    {
        "code": "CSC-206",
        "name": "Software Engineering",
        "url": "https://drive.google.com/drive/folders/11q1soB97Frs9RTz9HL_16i319-vIKink",
        "aliases": ["se", "softeng"],
    },
    {
        "code": "DAI-101",
        "name": "Data Science",
        "url": "https://drive.google.com/drive/folders/11q1soB97Frs9RTz9HL_16i319-vIKink",
        "aliases": ["dai", "ds", "data science"],
    },
    {
        "code": "MAO-101",
        "name": "Optimization Techniques",
        "url": "https://drive.google.com/drive/folders/11q1soB97Frs9RTz9HL_16i319-vIKink",
        "aliases": ["mao", "opt", "optimization"],
    },
]


@router.get("/api/v2/courses")
async def api_get_courses():
    raw_courses = await asyncio.to_thread(load_courses)
    courses = await asyncio.to_thread(attach_course_vault_paths, raw_courses)
    return {"status": "success", "courses": courses}


@router.post("/api/v2/courses")
async def api_save_course(payload: CoursePayload):
    safe_url = _validate_safe_course_url(payload.url)
    code = payload.code.strip()
    name = payload.name.strip()
    if not code or not name:
        raise HTTPException(status_code=400, detail="Course code and name are required")
    await asyncio.to_thread(upsert_course, code, name, safe_url)
    if payload.vault_path is not None:
        await asyncio.to_thread(set_course_vault_path, code, payload.vault_path)
    raw_courses = await asyncio.to_thread(load_courses)
    courses = await asyncio.to_thread(attach_course_vault_paths, raw_courses)
    return {"status": "success", "courses": courses}


@router.post("/api/v2/courses/import-semester-2-2")
async def api_import_semester_2_2():
    """Import Semester 2.2 courses (Class Work/2.2, starting Jan 7) + shorthand aliases."""
    from pathlib import Path
    from v2.backend.core.storage import vault_supervisor

    existing = await asyncio.to_thread(load_courses)
    tier = await vault_supervisor.check_tier_health()
    active_dir = vault_supervisor.get_active_read_dir(tier)

    added: list[str] = []
    aliases = await asyncio.to_thread(get_course_aliases)
    for item in SEMESTER_2_2_COURSES:
        code = item["code"]
        prev = existing.get(code, {})
        url = (prev.get("url") if isinstance(prev, dict) else "") or item["url"]
        await asyncio.to_thread(upsert_course, code, item["name"], url)
        if code not in existing:
            added.append(code)
        aliases[code] = sorted(
            {
                a.strip().lower()
                for a in ([*(aliases.get(code) or []), *item["aliases"]])
                if str(a).strip()
            }
        )
        # Auto-link matching local Vault folder if present (e.g., Class Work/2.2/CSC-204* or 2.2/CSC-204*)
        for parent_rel in ("Class Work/2.2", "2.2", "Courses"):
            parent_dir = active_dir / parent_rel
            if parent_dir.is_dir():
                for child in parent_dir.iterdir():
                    if child.is_dir() and child.name.upper().startswith(code.upper()):
                        rel_link = f"{parent_rel}/{child.name}"
                        await asyncio.to_thread(set_course_vault_path, code, rel_link)
                        break

    await asyncio.to_thread(save_course_aliases, aliases)
    raw_courses = await asyncio.to_thread(load_courses)
    courses = await asyncio.to_thread(attach_course_vault_paths, raw_courses)
    return {
        "status": "success",
        "added": added,
        "count": len(SEMESTER_2_2_COURSES),
        "courses": courses,
        "aliases": aliases,
    }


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
    if payload.vault_path is not None:
        await asyncio.to_thread(set_course_vault_path, code, payload.vault_path)
    raw_updated = await asyncio.to_thread(load_courses)
    updated_courses = await asyncio.to_thread(attach_course_vault_paths, raw_updated)
    return {
        "status": "success",
        "course": updated_courses.get(code, course),
        "courses": updated_courses,
    }


@router.delete("/api/v2/courses/{code}")
async def api_delete_course(code: str):
    ok = await asyncio.to_thread(delete_course, code)
    if not ok:
        raise HTTPException(status_code=404, detail="Course not found or delete failed")
    await asyncio.to_thread(set_course_vault_path, code, None)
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


class HabitModePayload(BaseModel):
    mode_id: str


class HabitItemsPayload(BaseModel):
    mode_id: str
    mode_name: Optional[str] = None
    description: Optional[str] = None
    items: list[Dict[str, Any]]


class MilestonesPayload(BaseModel):
    milestones: list[Dict[str, Any]]


class CourseAliasesPayload(BaseModel):
    aliases: Dict[str, str]


class EmailTriageRulesPayload(BaseModel):
    event_keywords: Optional[list[str]] = None
    noise_triggers: Optional[list[str]] = None
    noise_sender_domains: Optional[list[str]] = None
    category_rules: Optional[Dict[str, list[str]]] = None


class RulesResetPayload(BaseModel):
    target: str = "all"


@router.get("/api/v2/ritual")
async def api_get_ritual(date: Optional[str] = None):
    status = await asyncio.to_thread(get_habit_status, date)
    return {"status": "success", "data": status}


@router.post("/api/v2/ritual/toggle")
async def api_toggle_ritual(payload: RitualTogglePayload):
    ok, res = await asyncio.to_thread(toggle_habit_item, payload.item, payload.date)
    if not ok:
        raise HTTPException(
            status_code=422,
            detail=res.get("detail", f"Invalid habit item {payload.item!r}"),
        )
    return {"status": "success", "data": res}


@router.get("/api/v2/habits")
async def api_get_habits(date: Optional[str] = None):
    status = await asyncio.to_thread(get_habit_status, date)
    milestones = await asyncio.to_thread(get_milestones)
    return {"status": "success", "data": status, "milestones": milestones}


@router.put("/api/v2/habits/mode")
async def api_set_habit_mode(payload: HabitModePayload):
    try:
        updated = await asyncio.to_thread(set_active_habit_mode, payload.mode_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "success", "data": updated}


@router.put("/api/v2/habits/items")
async def api_update_habit_items(payload: HabitItemsPayload):
    try:
        updated = await asyncio.to_thread(
            update_mode_habits,
            payload.mode_id,
            payload.items,
            mode_name=payload.mode_name,
            description=payload.description,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "success", "data": updated}


@router.get("/api/v2/milestones")
async def api_get_milestones():
    items = await asyncio.to_thread(get_milestones)
    return {"status": "success", "milestones": items}


@router.put("/api/v2/milestones")
async def api_put_milestones(payload: MilestonesPayload):
    try:
        saved = await asyncio.to_thread(save_milestones, payload.milestones)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "success", "milestones": saved}


@router.get("/api/v2/rules")
async def api_get_rules():
    aliases = await asyncio.to_thread(get_course_aliases)
    triage = await asyncio.to_thread(get_email_triage_rules)
    return {"status": "success", "course_aliases": aliases, "email_triage_rules": triage}


@router.put("/api/v2/rules/course-aliases")
async def api_put_course_aliases(payload: CourseAliasesPayload):
    try:
        saved = await asyncio.to_thread(save_course_aliases, payload.aliases)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "success", "course_aliases": saved}


@router.put("/api/v2/rules/email-triage")
async def api_put_email_triage(payload: EmailTriageRulesPayload):
    body = payload.model_dump(exclude_none=True)
    saved = await asyncio.to_thread(save_email_triage_rules, body)
    return {"status": "success", "email_triage_rules": saved}


@router.post("/api/v2/rules/reset")
async def api_reset_rules(payload: Optional[RulesResetPayload] = None):
    target = payload.target if payload else "all"
    res = await asyncio.to_thread(reset_rules_to_defaults, target)
    return {"status": "success", **res}
