"""
OmniDash v2 Google Connections Router (`/api/v2/integrations/*`).
Provides unified Google OAuth2 setup plus Google Calendar, Gmail, and selective Drive folder syncing.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from v2.backend.services.inbox import sync_email_inbox
from v2.backend.services.google_sync import (
    add_drive_sync_folder,
    clear_google_oauth,
    complete_google_oauth_callback,
    create_google_auth_url,
    get_unified_integrations_status,
    list_drive_sync_folders,
    list_remote_drive_folders,
    remove_drive_sync_folder,
    save_calendar_sync_config,
    save_google_oauth_client,
    sync_drive_folders,
    sync_google_calendar,
)

router = APIRouter(prefix="/api/v2/integrations", tags=["integrations"])


class OAuthClientPayload(BaseModel):
    client_id: str
    client_secret: str


class CalendarConfigPayload(BaseModel):
    ics_url: str = ""


class DriveFolderRulePayload(BaseModel):
    folder_input: str
    local_subfolder: str = ""
    name: str = ""


class DriveSyncPayload(BaseModel):
    rule_id: Optional[str] = None


@router.get("/status")
async def api_integrations_status():
    status = await asyncio.to_thread(get_unified_integrations_status)
    return {"status": "success", **status}


@router.post("/google/oauth-config")
async def api_save_google_oauth_config(payload: OAuthClientPayload):
    try:
        await asyncio.to_thread(save_google_oauth_client, payload.client_id, payload.client_secret)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "success", "message": "Google OAuth client saved (encrypted at rest)"}


@router.get("/google/auth-url")
async def api_google_auth_url(request: Request):
    callback_url = str(request.url_for("api_google_oauth_callback"))
    try:
        auth_url = await asyncio.to_thread(create_google_auth_url, callback_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "success", "auth_url": auth_url, "redirect_uri": callback_url}


@router.get("/google/callback", name="api_google_oauth_callback")
async def api_google_oauth_callback(
    request: Request,
    code: str = Query(default=""),
    state: str = Query(default=""),
    error: str = Query(default=""),
):
    if error:
        return RedirectResponse(url=f"/reference?tab=connections&oauth_error={error}")
    if not code or not state:
        raise HTTPException(status_code=400, detail="Missing code or state")

    callback_url = str(request.url_for("api_google_oauth_callback"))
    ok, msg = await complete_google_oauth_callback(code, state, callback_url)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return RedirectResponse(url="/reference?tab=connections&connected=1")


@router.post("/google/disconnect")
async def api_google_disconnect():
    await asyncio.to_thread(clear_google_oauth)
    return {"status": "success", "message": "Google OAuth disconnected"}


@router.post("/calendar/config")
async def api_calendar_sync_config(payload: CalendarConfigPayload):
    try:
        cfg = await asyncio.to_thread(save_calendar_sync_config, payload.ics_url)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "success", "calendar": cfg}


@router.post("/calendar/sync")
async def api_calendar_sync_now():
    try:
        res = await sync_google_calendar()
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"status": "success", **res}


@router.get("/drive/folders")
async def api_list_drive_folders():
    folders = await asyncio.to_thread(list_drive_sync_folders)
    return {"status": "success", "folders": folders}


@router.post("/drive/folders")
async def api_add_drive_folder(payload: DriveFolderRulePayload):
    try:
        rule = await asyncio.to_thread(
            add_drive_sync_folder,
            payload.folder_input,
            payload.local_subfolder,
            payload.name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    folders = await asyncio.to_thread(list_drive_sync_folders)
    return {"status": "success", "folder": rule, "folders": folders}


@router.delete("/drive/folders/{rule_id}")
async def api_delete_drive_folder(rule_id: str):
    ok = await asyncio.to_thread(remove_drive_sync_folder, rule_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Drive folder rule not found")
    return {"status": "success", "deleted": rule_id}


@router.get("/drive/remote-folders")
async def api_list_remote_drive_folders():
    try:
        folders = await list_remote_drive_folders()
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"status": "success", "folders": folders}


@router.post("/drive/sync")
async def api_sync_drive_folders(payload: Optional[DriveSyncPayload] = None):
    rule_id = payload.rule_id if payload else None
    try:
        res = await sync_drive_folders(rule_id=rule_id)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "success", **res}


@router.post("/google/sync-all")
async def api_sync_all_google_services():
    """Unified sync across Gmail, Google Calendar, and configured Google Drive folders."""
    results: dict = {}

    ok_gmail, gmail_res = await asyncio.to_thread(sync_email_inbox, days_back=7)
    results["gmail"] = {"ok": ok_gmail, **(gmail_res if isinstance(gmail_res, dict) else {"message": str(gmail_res)})}

    try:
        cal_res = await sync_google_calendar()
        results["calendar"] = {"ok": True, **cal_res}
    except Exception as exc:
        results["calendar"] = {"ok": False, "message": str(exc)}

    try:
        drive_res = await sync_drive_folders(rule_id=None)
        results["drive"] = {"ok": True, **drive_res}
    except Exception as exc:
        results["drive"] = {"ok": False, "message": str(exc)}

    return {"status": "success", "results": results}
