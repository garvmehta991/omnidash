"""
OmniDash v2 Academic Inbox Router (`/api/v2/inbox/*`).
Manages IMAP configuration, sync, thread inspection, attachment vault export, and deadline triage.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel

from v2.backend.core.config import settings
from v2.backend.services.db import (
    db_clear_pending_inbox_items,
    db_get_inbox_item,
    db_list_inbox_items,
)
from v2.backend.services.inbox import (
    clear_imap_config,
    disconnect_email,
    dismiss_inbox_candidate,
    fetch_email_details_on_demand,
    get_email_service_status,
    save_attachment_to_vault,
    save_imap_config,
    save_inbox_candidate_to_deadlines_and_calendar,
    sync_email_inbox,
)

router = APIRouter(prefix="/api/v2/inbox", tags=["inbox"])


class ImapConfigPayload(BaseModel):
    email: str
    app_password: str


class InboxSavePayload(BaseModel):
    title: Optional[str] = None
    course: Optional[str] = None
    due_date: Optional[str] = None
    add_to_calendar: bool = True


class AttachmentVaultPayload(BaseModel):
    dest_folder: Optional[str] = None


@router.get("")
async def api_inbox_list(status: str = "pending", limit: int = 50):
    items = await asyncio.to_thread(db_list_inbox_items, status=status, limit=limit)
    conn_info = await asyncio.to_thread(get_email_service_status)
    return {
        "status": "success",
        "connected": conn_info["connected"],
        "configured": conn_info["configured"],
        "email_address": conn_info["email_address"],
        "mode": conn_info["mode"],
        "last_synced": conn_info["last_synced"],
        "last_error": conn_info.get("last_error"),
        "items": items,
        "count": len(items),
    }


@router.get("/config")
async def api_inbox_config_get():
    info = await asyncio.to_thread(get_email_service_status)
    return {"status": "success", **info}


@router.post("/config")
async def api_inbox_config_post(payload: ImapConfigPayload):
    if not payload.email.strip() or not payload.app_password.strip():
        raise HTTPException(
            status_code=400, detail="Email address and App Password are required"
        )
    ok, msg = await asyncio.to_thread(
        save_imap_config, payload.email.strip(), payload.app_password.strip()
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    sync_ok, sync_res = await asyncio.to_thread(sync_email_inbox, days_back=7)
    pending = await asyncio.to_thread(db_list_inbox_items, status="pending")
    return {
        "status": "success",
        "message": msg,
        "sync_result": sync_res if sync_ok else None,
        "items": pending,
        "count": len(pending),
    }


@router.post("/disconnect")
async def api_inbox_disconnect():
    await asyncio.to_thread(disconnect_email)
    return {"status": "success", "message": "Email disconnected successfully"}


@router.post("/imap/clear")
async def api_inbox_clear_imap():
    await asyncio.to_thread(clear_imap_config)
    return {"status": "success", "message": "Stored IMAP configuration cleared"}


@router.post("/clear-pending")
async def api_inbox_clear_pending():
    cleared = await asyncio.to_thread(db_clear_pending_inbox_items)
    return {"status": "success", "cleared": cleared, "items": [], "count": 0}


@router.post("/sync")
async def api_inbox_sync(days: int = Query(default=7, ge=1, le=90)):
    ok, res = await asyncio.to_thread(sync_email_inbox, days_back=days)
    if not ok:
        err_code = res.get("error")
        code = 400 if err_code == "not_configured" else 502
        raise HTTPException(status_code=code, detail=res.get("message", "Sync failed"))
    pending = await asyncio.to_thread(db_list_inbox_items, status="pending")
    return {"status": "success", **res, "items": pending, "count": len(pending)}


@router.get("/{item_id}")
async def api_inbox_get_item(item_id: str):
    item = await asyncio.to_thread(fetch_email_details_on_demand, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Candidate not found")
    return {"status": "success", "item": item}


@router.get("/{item_id}/attachment/{att_idx}")
async def api_inbox_get_attachment(item_id: str, att_idx: int):
    item = await asyncio.to_thread(db_get_inbox_item, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Candidate not found")
    attachments = item.get("attachments") or []
    if att_idx < 0 or att_idx >= len(attachments):
        raise HTTPException(status_code=404, detail="Attachment not found")
    att = attachments[att_idx]
    file_path = att.get("file_path")
    if not file_path:
        raise HTTPException(status_code=404, detail="Attachment file missing")

    resolved = Path(file_path).resolve()
    allowed_roots = [
        Path(settings.DATA_DIR).resolve(),
        Path(settings.USER_VAULT_DIR).resolve(),
        Path(settings.EXTERNAL_VAULT_DIR).resolve(),
    ]
    if not any(resolved.is_relative_to(root) for root in allowed_roots):
        raise HTTPException(status_code=403, detail="Forbidden attachment path")
    if not resolved.is_file():
        raise HTTPException(status_code=404, detail="Attachment file missing")

    return FileResponse(
        path=str(resolved),
        media_type=att.get("content_type", "application/octet-stream"),
        filename=att.get("filename", "attachment"),
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none';",
        },
    )


@router.post("/{item_id}/attachment/{att_idx}/save-to-vault")
async def api_inbox_save_attachment(
    item_id: str, att_idx: int, payload: Optional[AttachmentVaultPayload] = None
):
    dest = payload.dest_folder if payload else None
    ok, msg, info = await asyncio.to_thread(
        save_attachment_to_vault, item_id, att_idx, custom_dest_dir=dest
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"status": "success", "message": msg, **info}


@router.post("/{item_id}/save")
async def api_inbox_save(item_id: str, payload: Optional[InboxSavePayload] = None):
    body = payload or InboxSavePayload()
    ok, msg, details = await asyncio.to_thread(
        save_inbox_candidate_to_deadlines_and_calendar,
        item_id,
        title=body.title,
        course=body.course,
        due_date=body.due_date,
        add_to_calendar=body.add_to_calendar,
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"status": "success", "message": msg, **details}


@router.post("/{item_id}/dismiss")
async def api_inbox_dismiss(item_id: str):
    ok = await asyncio.to_thread(dismiss_inbox_candidate, item_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Candidate not found")
    return {"status": "success", "message": "Dismissed"}
