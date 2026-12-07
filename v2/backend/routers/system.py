"""
OmniDash v2 System, Dashboard Summary, Capture, Search, Digest & Config Router.
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from v2.backend.core.security import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    create_session_cookie_value,
    is_session_auth_required,
    scrub_sensitive_config,
    verify_admin_password,
    verify_session_cookie_value,
)
from v2.backend.db.engine import get_db
from v2.backend.services.capture import parse_and_capture
from v2.backend.services.codeforces import get_cf_stats
from v2.backend.services.config import (
    load_config,
    load_courses,
    load_deadlines,
    save_config,
)
from v2.backend.services.contests import get_contest_data
from v2.backend.services.db import (
    db_delete_quick_note,
    db_get_quick_notes,
    db_list_inbox_items,
)
from v2.backend.services.habits import get_habit_status, get_milestones
from v2.backend.services.digest import compile_weekly_digest, send_weekly_digest
from v2.backend.services.review import build_sunday_review, rollover_unfinished_tasks
from v2.backend.services.gamification import async_get_gamification_snapshot
from v2.backend.services.inbox import get_email_service_status
from v2.backend.services.quote import get_daily_quote
from v2.backend.services.search import index_vault_and_puzzles, search_fts

router = APIRouter(prefix="/api/v2", tags=["system"])


class AuthLoginPayload(BaseModel):
    password: str


@router.get("/auth/status")
async def api_auth_status(request: Request):
    auth_req = is_session_auth_required()
    cookie_val = request.cookies.get(SESSION_COOKIE_NAME)
    authenticated = True if not auth_req else verify_session_cookie_value(cookie_val)
    return {
        "status": "success",
        "auth_required": auth_req,
        "authenticated": authenticated,
    }


@router.post("/auth/login")
async def api_auth_login(payload: AuthLoginPayload, request: Request, response: Response):
    if not verify_admin_password(payload.password):
        raise HTTPException(status_code=401, detail="Invalid password")
    token = create_session_cookie_value()
    is_https = (
        request.url.scheme == "https"
        or (request.headers.get("x-forwarded-proto") or "").strip().lower() == "https"
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        path="/",
        secure=is_https,
    )
    return {"status": "success", "authenticated": True}


@router.post("/auth/logout")
async def api_auth_logout(response: Response):
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="lax")
    return {"status": "success", "authenticated": False}


@router.get("/health")
async def api_health():
    return {"status": "ok", "version": "2.0.0", "engine": "FastAPI ASGI"}


@router.get("/dashboard/summary")
async def api_dashboard_summary(db: AsyncSession = Depends(get_db)):
    """Single-roundtrip aggregated bootstrap payload for the Home Dashboard."""
    (
        raw_cfg,
        deadlines,
        courses,
        contests_data,
        ritual,
        milestones,
        quote,
        cf_stats,
        inbox_items,
        inbox_status,
        quick_notes,
    ) = await asyncio.gather(
        asyncio.to_thread(load_config),
        asyncio.to_thread(load_deadlines),
        asyncio.to_thread(load_courses),
        asyncio.to_thread(get_contest_data),
        asyncio.to_thread(get_habit_status, None),
        asyncio.to_thread(get_milestones),
        asyncio.to_thread(get_daily_quote, False, None),
        asyncio.to_thread(get_cf_stats),
        asyncio.to_thread(db_list_inbox_items, "pending", 50),
        asyncio.to_thread(get_email_service_status),
        asyncio.to_thread(db_get_quick_notes, 30),
    )
    from v2.backend.services.vault_workspace import attach_course_vault_paths

    gamification = await async_get_gamification_snapshot(db)
    courses_with_vault = await asyncio.to_thread(attach_course_vault_paths, courses)
    return {
        "status": "success",
        "config": scrub_sensitive_config(raw_cfg),
        "milestones": milestones,
        "deadlines": deadlines,
        "courses": courses_with_vault,
        "contests": contests_data.get("contests", []) if isinstance(contests_data, dict) else [],
        "ritual": ritual,
        "quote": quote,
        "codeforces": cf_stats,
        "inbox": {
            "connected": inbox_status["connected"],
            "configured": inbox_status["configured"],
            "email_address": inbox_status["email_address"],
            "mode": inbox_status["mode"],
            "last_synced": inbox_status["last_synced"],
            "last_error": inbox_status.get("last_error"),
            "items": inbox_items,
            "count": len(inbox_items),
        },
        "quick_notes": quick_notes,
        "gamification": gamification,
    }


# ==========================================
# Quick Capture & Notes
# ==========================================


@router.get("/quick-capture")
async def api_quick_capture_get_rejected():
    raise HTTPException(
        status_code=405,
        detail="Method Not Allowed: use POST /api/v2/quick-capture",
    )


@router.post("/quick-capture")
async def api_quick_capture(
    request: Request,
    text: Optional[str] = None,
    q: Optional[str] = None,
    type: Optional[str] = None,
):
    raw_text = (text or q or "").strip()
    cap_type = type
    if request.method == "POST":
        try:
            body = await request.json()
            if isinstance(body, dict):
                raw_text = str(
                    body.get("text")
                    or body.get("content")
                    or body.get("line")
                    or body.get("q")
                    or raw_text
                ).strip()
                cap_type = body.get("type") or cap_type
        except Exception:
            pass

    if not raw_text:
        raise HTTPException(status_code=400, detail="Missing 'text' parameter")

    result = await asyncio.to_thread(parse_and_capture, raw_text, capture_type=cap_type)
    if result.get("status") != "success":
        raise HTTPException(status_code=400, detail=result.get("message", "Capture failed"))
    return result


@router.post("/capture")
async def api_capture_alias(request: Request):
    return await api_quick_capture(request=request)


@router.get("/capture")
async def api_get_capture_alias(limit: int = Query(default=50, ge=1, le=200)):
    notes = await asyncio.to_thread(db_get_quick_notes, limit=limit)
    return {"status": "success", "notes": notes, "items": notes}


@router.get("/quick-notes")
async def api_get_quick_notes(limit: int = Query(default=50, ge=1, le=200)):
    notes = await asyncio.to_thread(db_get_quick_notes, limit=limit)
    return {"status": "success", "notes": notes}


@router.delete("/quick-notes/{note_id}")
async def api_delete_quick_note(note_id: str):
    ok = await asyncio.to_thread(db_delete_quick_note, note_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Note not found")
    return {"status": "success", "deleted": note_id}


# ==========================================
# Full-Text Search
# ==========================================


@router.get("/search")
async def api_search(
    q: str = "",
    scope: str = "all",
    limit: int = Query(default=30, ge=1, le=100),
):
    clean_q = q.strip()
    clean_scope = scope.strip().lower()
    if not clean_q:
        return {"status": "success", "query": "", "scope": clean_scope, "count": 0, "results": []}

    results = await asyncio.to_thread(
        search_fts,
        clean_q,
        scope=clean_scope if clean_scope in ("vault", "puzzles") else None,
        limit=limit,
    )
    return {
        "status": "success",
        "query": clean_q,
        "scope": clean_scope,
        "count": len(results),
        "results": results,
    }


@router.post("/search/reindex")
async def api_search_reindex():
    stats = await asyncio.to_thread(index_vault_and_puzzles, force=True)
    return {"status": "success", "stats": stats}


# ==========================================
# Digest & Config (Secret-Scrubbed)
# ==========================================


@router.get("/digest/preview")
async def api_digest_preview():
    digest = await asyncio.to_thread(build_sunday_review)
    return {"status": "success", "digest": digest}


@router.post("/digest/rollover")
async def api_digest_rollover(request: Request):
    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="JSON body expected")
    raw_ids = body.get("deadline_ids") or []
    if not isinstance(raw_ids, list) or not raw_ids:
        raise HTTPException(status_code=422, detail="'deadline_ids' must be a non-empty list")
    shift_days = int(body.get("shift_days", 7) or 7)
    target_date = body.get("target_date")
    result = await asyncio.to_thread(
        rollover_unfinished_tasks,
        [str(i) for i in raw_ids],
        shift_days=shift_days,
        target_date=str(target_date) if target_date else None,
    )
    return {"status": "success", **result}


@router.post("/digest/send")
async def api_digest_send(request: Request, force: bool = False):
    use_force = force
    try:
        body = await request.json()
        if isinstance(body, dict) and "force" in body:
            use_force = bool(body["force"])
    except Exception:
        pass
    res = await asyncio.to_thread(send_weekly_digest, force=use_force)
    return {"status": "success", **res}


@router.get("/config")
async def api_get_config():
    cfg = await asyncio.to_thread(load_config)
    return {"status": "success", "config": scrub_sensitive_config(cfg)}


@router.post("/config")
async def api_post_config(request: Request):
    data: Dict[str, Any] = await request.json()
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="JSON object expected")
    sanitized = dict(data)
    if "refresh_interval_seconds" in sanitized:
        try:
            raw_interval = int(sanitized["refresh_interval_seconds"])
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=422, detail="refresh_interval_seconds must be an integer >= 60"
            ) from exc
        sanitized["refresh_interval_seconds"] = max(60, min(86400, raw_interval))
    await asyncio.to_thread(save_config, sanitized)
    cfg = await asyncio.to_thread(load_config)
    return {"status": "success", "config": scrub_sensitive_config(cfg)}
