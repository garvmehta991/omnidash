"""
OmniDash v2 Unified Google Workspace Connections Service.
Manages encrypted Google OAuth client/token storage and sync for:
  1. Gmail (delegating to inbox service / OAuth gmail.readonly)
  2. Google Calendar (Calendar v3 API or SSRF-safe .ics feed -> timetable_events)
  3. Google Drive (selective folder-to-Vault syncing -> ResilientVaultSupervisor)
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import logging
import os
from pathlib import Path
import re
import secrets
import time
from typing import Any, Dict, List, Optional, Tuple
import urllib.parse
import uuid

import httpx
from sqlalchemy.dialects.postgresql import insert as pg_insert

from v2.backend.core.config import settings
from v2.backend.core.crypto import decrypt_secret, encrypt_secret
from v2.backend.core.storage import vault_supervisor
from v2.backend.core.timeutil import IST, now_ist
from v2.backend.db.engine import run_sync_db
from v2.backend.db.models import TimetableEvent
from v2.backend.services.db import (
    db_delete_inbox_token,
    db_get_app_state,
    db_get_config,
    db_get_inbox_token,
    db_save_inbox_token,
    db_set_app_state,
    db_set_config,
)
from v2.backend.services.inbox import (
    GOOGLE_AUTH_URI,
    GOOGLE_TOKEN_URI,
    get_email_service_status,
    get_oauth_config as get_legacy_oauth_config,
)
from v2.backend.services.search import index_vault_and_puzzles

logger = logging.getLogger("omnidash.v2.google_sync")

GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/userinfo.email",
]

DRIVE_FOLDER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
DRIVE_URL_FOLDER_RE = re.compile(r"/folders/([A-Za-z0-9_-]{8,128})")

GOOGLE_WORKSPACE_EXPORT_MAP: Dict[str, Tuple[str, str]] = {
    "application/vnd.google-apps.document": ("application/pdf", ".pdf"),
    "application/vnd.google-apps.spreadsheet": ("text/csv", ".csv"),
    "application/vnd.google-apps.presentation": ("application/pdf", ".pdf"),
    "application/vnd.google-apps.drawing": ("image/png", ".png"),
}

_OAUTH_STATE_KEY = "google_oauth_pending_state"


def get_google_oauth_client() -> Optional[Dict[str, str]]:
    """Loads Google OAuth client credentials (DB encrypted config -> env/file fallback)."""
    raw_cfg = db_get_config("google_oauth_client", default=None)
    if isinstance(raw_cfg, dict) and raw_cfg.get("client_id") and raw_cfg.get("client_secret"):
        try:
            secret = decrypt_secret(str(raw_cfg["client_secret"]))
        except ValueError:
            secret = ""
        if secret:
            return {
                "client_id": str(raw_cfg["client_id"]).strip(),
                "client_secret": secret.strip(),
                "auth_uri": str(raw_cfg.get("auth_uri") or GOOGLE_AUTH_URI),
                "token_uri": str(raw_cfg.get("token_uri") or GOOGLE_TOKEN_URI),
            }

    legacy = get_legacy_oauth_config()
    if legacy and legacy.get("client_id") and legacy.get("client_secret"):
        return {
            "client_id": str(legacy["client_id"]).strip(),
            "client_secret": str(legacy["client_secret"]).strip(),
            "auth_uri": str(legacy.get("auth_uri") or GOOGLE_AUTH_URI),
            "token_uri": str(legacy.get("token_uri") or GOOGLE_TOKEN_URI),
        }
    return None


def save_google_oauth_client(client_id: str, client_secret: str) -> None:
    """Encrypts client_secret at rest via Fernet and persists Google OAuth client settings."""
    cid = (client_id or "").strip()
    sec = (client_secret or "").strip()
    if not cid or not sec:
        raise ValueError("Both OAuth Client ID and Client Secret are required")
    db_set_config(
        "google_oauth_client",
        {
            "client_id": cid,
            "client_secret": encrypt_secret(sec),
            "auth_uri": GOOGLE_AUTH_URI,
            "token_uri": GOOGLE_TOKEN_URI,
            "updated_at": now_ist().isoformat(),
        },
    )


def clear_google_oauth() -> None:
    """Clears stored Google OAuth tokens and pending state."""
    db_delete_inbox_token("primary")
    db_set_app_state(_OAUTH_STATE_KEY, None)


def create_google_auth_url(redirect_uri: str) -> str:
    """Creates Google OAuth consent URL requesting Gmail, Calendar, and Drive read-only scopes."""
    cfg = get_google_oauth_client()
    if not cfg:
        raise ValueError("Google OAuth Client ID & Secret must be configured first")
    state_token = secrets.token_urlsafe(24)
    db_set_app_state(
        _OAUTH_STATE_KEY,
        {"state": state_token, "ts": int(time.time()), "redirect_uri": redirect_uri},
    )
    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(GOOGLE_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state_token,
    }
    return f"{cfg.get('auth_uri', GOOGLE_AUTH_URI)}?{urllib.parse.urlencode(params)}"


async def complete_google_oauth_callback(code: str, state: str, redirect_uri: str) -> Tuple[bool, str]:
    """Verifies CSRF state, exchanges code for encrypted OAuth tokens, and saves user email."""
    pending = db_get_app_state(_OAUTH_STATE_KEY, default=None)
    if not isinstance(pending, dict) or not pending.get("state"):
        return False, "Missing or expired OAuth state"
    if int(time.time()) - int(pending.get("ts") or 0) > 900:
        db_set_app_state(_OAUTH_STATE_KEY, None)
        return False, "OAuth state expired; please retry"
    if not hmac.compare_digest(str(state or ""), str(pending["state"])):
        return False, "Invalid OAuth state parameter"

    cfg = get_google_oauth_client()
    if not cfg:
        return False, "Google OAuth client not configured"

    stored_redirect = str(pending.get("redirect_uri") or redirect_uri)
    db_set_app_state(_OAUTH_STATE_KEY, None)

    async with httpx.AsyncClient(timeout=12.0) as client:
        res = await client.post(
            cfg.get("token_uri", GOOGLE_TOKEN_URI),
            data={
                "code": code,
                "client_id": cfg["client_id"],
                "client_secret": cfg["client_secret"],
                "redirect_uri": stored_redirect,
                "grant_type": "authorization_code",
            },
        )
        data = res.json()
        if res.status_code != 200 or "access_token" not in data:
            err = data.get("error_description") or data.get("error") or f"HTTP {res.status_code}"
            return False, str(err)

        access_tok = str(data["access_token"])
        refresh_tok = str(data.get("refresh_token") or "")
        expires_in = int(data.get("expires_in") or 3600)
        granted_scopes = str(data.get("scope") or " ".join(GOOGLE_SCOPES))

        email_addr = ""
        try:
            u_res = await client.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {access_tok}"},
            )
            if u_res.status_code == 200:
                email_addr = str(u_res.json().get("email") or "").strip()
        except Exception:
            pass

    db_save_inbox_token(
        {
            "access_token": access_tok,
            "refresh_token": refresh_tok,
            "token_expiry": (datetime.now() + timedelta(seconds=expires_in)).isoformat(),
            "scopes": granted_scopes,
        }
    )
    if email_addr:
        db_set_config("google_connected_account", {"email": email_addr, "updated_at": now_ist().isoformat()})
    return True, f"Connected Google account{f' ({email_addr})' if email_addr else ''}"


async def get_valid_google_access_token() -> Optional[str]:
    """Returns a valid decrypted Google OAuth access token, refreshing when close to expiry."""
    token = db_get_inbox_token("primary")
    if not token or not token.get("access_token"):
        return None

    expiry_str = token.get("token_expiry")
    needs_refresh = False
    if expiry_str:
        try:
            expiry_dt = datetime.fromisoformat(str(expiry_str))
            if datetime.now() > expiry_dt - timedelta(minutes=2):
                needs_refresh = True
        except Exception:
            pass

    if not needs_refresh:
        return str(token["access_token"])

    refresh_tok = token.get("refresh_token")
    cfg = get_google_oauth_client()
    if not refresh_tok or not cfg:
        return str(token["access_token"])

    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.post(
            cfg.get("token_uri", GOOGLE_TOKEN_URI),
            data={
                "client_id": cfg["client_id"],
                "client_secret": cfg["client_secret"],
                "refresh_token": refresh_tok,
                "grant_type": "refresh_token",
            },
        )
        if res.status_code == 200:
            data = res.json()
            if "access_token" in data:
                new_access = str(data["access_token"])
                expires_in = int(data.get("expires_in") or 3600)
                db_save_inbox_token(
                    {
                        "access_token": new_access,
                        "refresh_token": refresh_tok,
                        "token_expiry": (datetime.now() + timedelta(seconds=expires_in)).isoformat(),
                        "scopes": str(data.get("scope") or token.get("scopes") or ""),
                    }
                )
                return new_access
    return None


# ==============================================================================
# Google Drive Selective Folder Sync
# ==============================================================================


def extract_drive_folder_id(raw: str) -> str:
    """Extracts and validates a Google Drive folder ID from a URL or bare ID string."""
    cleaned = (raw or "").strip()
    if not cleaned:
        raise ValueError("Google Drive folder URL or ID is required")
    m = DRIVE_URL_FOLDER_RE.search(cleaned)
    candidate = m.group(1) if m else cleaned
    if not DRIVE_FOLDER_ID_RE.match(candidate):
        raise ValueError("Invalid Google Drive folder URL or ID")
    return candidate


def list_drive_sync_folders() -> List[Dict[str, Any]]:
    raw = db_get_config("google_drive_sync_folders", default=[])
    if not isinstance(raw, list):
        return []
    return [dict(item) for item in raw if isinstance(item, dict)]


def add_drive_sync_folder(
    folder_input: str,
    local_subfolder: str = "",
    name: str = "",
) -> Dict[str, Any]:
    folder_id = extract_drive_folder_id(folder_input)
    raw_local = (local_subfolder or "").strip()
    sanitized_local = vault_supervisor.sanitize_rel_path(raw_local, allow_root=True)
    if sanitized_local is None or (
        sanitized_local and vault_supervisor.has_hidden_segment(sanitized_local)
    ):
        raise ValueError("Invalid local Vault subfolder path")

    existing = list_drive_sync_folders()
    for item in existing:
        if item.get("drive_folder_id") == folder_id and item.get("local_subfolder", "") == sanitized_local:
            raise ValueError("This Drive folder mapping already exists")

    entry = {
        "id": f"drv-{uuid.uuid4().hex[:10]}",
        "drive_folder_id": folder_id,
        "name": (name or "").strip() or f"Drive Folder ({folder_id[:8]}…)",
        "local_subfolder": sanitized_local,
        "enabled": True,
        "last_synced_at": None,
        "last_synced_count": 0,
        "last_error": None,
    }
    existing.append(entry)
    db_set_config("google_drive_sync_folders", existing)
    return entry


def remove_drive_sync_folder(rule_id: str) -> bool:
    existing = list_drive_sync_folders()
    updated = [item for item in existing if item.get("id") != rule_id]
    if len(updated) == len(existing):
        return False
    db_set_config("google_drive_sync_folders", updated)
    return True


def _safe_drive_folder_name(raw_name: str) -> str:
    base = Path(raw_name.replace("/", "_").replace("\\", "_")).name.strip().lstrip(".")
    return base or "folder"


def _safe_drive_filename(raw_name: str, fallback_ext: str = "") -> str:
    base = Path(raw_name.replace("/", "_").replace("\\", "_")).name.strip().lstrip(".")
    if not base:
        base = "drive_file"
    if fallback_ext and not base.lower().endswith(fallback_ext):
        base = f"{base}{fallback_ext}"
    return base


def _is_allowed_vault_filename(filename: str) -> bool:
    try:
        vault_supervisor.validate_file_extension(filename)
        return True
    except ValueError:
        return False


def _local_vault_file_matches_size(rel_target: str, expected_size: int) -> bool:
    if expected_size <= 0:
        return False
    try:
        sanitized = vault_supervisor.sanitize_rel_path(rel_target, allow_root=False)
        if not sanitized:
            return False
        local_candidate = vault_supervisor.resolve_safe_path(vault_supervisor.local_path, sanitized)
        return local_candidate.is_file() and local_candidate.stat().st_size == expected_size
    except Exception:
        return False


async def list_remote_drive_folders() -> List[Dict[str, Any]]:
    access_tok = await get_valid_google_access_token()
    if not access_tok:
        raise PermissionError("Google Drive OAuth is not connected")

    async with httpx.AsyncClient(timeout=12.0) as client:
        res = await client.get(
            "https://www.googleapis.com/drive/v3/files",
            headers={"Authorization": f"Bearer {access_tok}"},
            params={
                "q": "mimeType = 'application/vnd.google-apps.folder' and trashed = false",
                "fields": "files(id, name, modifiedTime)",
                "orderBy": "modifiedTime desc",
                "pageSize": 50,
            },
        )
        if res.status_code != 200:
            raise RuntimeError(f"Drive API error ({res.status_code})")
        files = res.json().get("files") or []
        return [
            {
                "id": str(f.get("id") or ""),
                "name": str(f.get("name") or "Untitled Folder"),
                "modified_time": f.get("modifiedTime"),
            }
            for f in files
            if f.get("id")
        ]


async def _sync_drive_folder_recursive(
    client: httpx.AsyncClient,
    access_tok: str,
    folder_id: str,
    rel_sub: str,
    max_bytes: int,
    visited_folders: set[str],
    depth: int = 0,
    max_depth: int = 8,
) -> int:
    if folder_id in visited_folders or depth > max_depth:
        return 0
    visited_folders.add(folder_id)

    count_here = 0
    page_token: Optional[str] = None
    subfolders: List[Tuple[str, str]] = []

    while True:
        params: Dict[str, Any] = {
            "q": f"'{folder_id}' in parents and trashed = false",
            "fields": "nextPageToken, files(id, name, mimeType, size)",
            "pageSize": 200,
            "supportsAllDrives": "true",
            "includeItemsFromAllDrives": "true",
        }
        if page_token:
            params["pageToken"] = page_token

        list_res = await client.get(
            "https://www.googleapis.com/drive/v3/files",
            headers={"Authorization": f"Bearer {access_tok}"},
            params=params,
        )
        if list_res.status_code != 200:
            raise RuntimeError(f"Drive API {list_res.status_code}: {list_res.text[:160]}")

        payload = list_res.json()
        for f in payload.get("files") or []:
            fid = str(f.get("id") or "")
            fname = str(f.get("name") or "file")
            mime = str(f.get("mimeType") or "")
            if not fid:
                continue

            if mime == "application/vnd.google-apps.folder":
                safe_sub_name = _safe_drive_folder_name(fname)
                next_rel = f"{rel_sub}/{safe_sub_name}" if rel_sub else safe_sub_name
                sanitized_rel = vault_supervisor.sanitize_rel_path(next_rel, allow_root=False)
                if sanitized_rel and not vault_supervisor.has_hidden_segment(sanitized_rel):
                    subfolders.append((fid, sanitized_rel))
                continue

            if mime == "application/vnd.google-apps.shortcut":
                continue

            size_val = int(f.get("size") or 0)
            if size_val > max_bytes:
                continue

            if mime in GOOGLE_WORKSPACE_EXPORT_MAP:
                export_mime, export_ext = GOOGLE_WORKSPACE_EXPORT_MAP[mime]
                safe_name = _safe_drive_filename(fname, export_ext)
                if not _is_allowed_vault_filename(safe_name):
                    continue
                dl_res = await client.get(
                    f"https://www.googleapis.com/drive/v3/files/{urllib.parse.quote(fid, safe='')}/export",
                    headers={"Authorization": f"Bearer {access_tok}"},
                    params={"mimeType": export_mime},
                )
            elif mime.startswith("application/vnd.google-apps."):
                continue
            else:
                safe_name = _safe_drive_filename(fname)
                if not _is_allowed_vault_filename(safe_name):
                    continue
                rel_target = f"{rel_sub}/{safe_name}" if rel_sub else safe_name
                if _local_vault_file_matches_size(rel_target, size_val):
                    continue
                dl_res = await client.get(
                    f"https://www.googleapis.com/drive/v3/files/{urllib.parse.quote(fid, safe='')}",
                    headers={"Authorization": f"Bearer {access_tok}"},
                    params={"alt": "media", "supportsAllDrives": "true"},
                )

            if dl_res.status_code != 200 or len(dl_res.content) > max_bytes:
                continue

            rel_target = f"{rel_sub}/{safe_name}" if rel_sub else safe_name
            await vault_supervisor.save_document(rel_target, dl_res.content)
            count_here += 1

        page_token = payload.get("nextPageToken")
        if not page_token:
            break

    for child_id, child_rel in subfolders:
        count_here += await _sync_drive_folder_recursive(
            client=client,
            access_tok=access_tok,
            folder_id=child_id,
            rel_sub=child_rel,
            max_bytes=max_bytes,
            visited_folders=visited_folders,
            depth=depth + 1,
            max_depth=max_depth,
        )

    return count_here


async def sync_drive_folders(rule_id: Optional[str] = None) -> Dict[str, Any]:
    """Syncs configured Google Drive folders (recursively) into the local Vault safely."""
    access_tok = await get_valid_google_access_token()
    if not access_tok:
        raise PermissionError("Google OAuth is not connected (connect Google first to sync Drive folders)")

    rules = list_drive_sync_folders()
    targets = [r for r in rules if r.get("enabled", True) and (not rule_id or r.get("id") == rule_id)]
    if not targets:
        raise ValueError("No matching Google Drive folder rules configured")

    max_bytes = int(settings.MAX_CONTENT_LENGTH)
    synced_total = 0
    errors: List[str] = []

    async with httpx.AsyncClient(timeout=30.0) as client:
        for rule in rules:
            if rule not in targets:
                continue
            folder_id = str(rule["drive_folder_id"])
            local_sub = str(rule.get("local_subfolder") or "").strip()
            try:
                count_here = await _sync_drive_folder_recursive(
                    client=client,
                    access_tok=access_tok,
                    folder_id=folder_id,
                    rel_sub=local_sub,
                    max_bytes=max_bytes,
                    visited_folders=set(),
                )
                synced_total += count_here
                rule["last_synced_at"] = now_ist().isoformat()
                rule["last_synced_count"] = count_here
                rule["last_error"] = None
            except Exception as exc:
                rule["last_error"] = str(exc)
                errors.append(f"{rule.get('name')}: {exc}")

    db_set_config("google_drive_sync_folders", rules)
    if synced_total > 0:
        try:
            index_vault_and_puzzles(force=False)
        except Exception:
            pass

    return {
        "synced_files": synced_total,
        "folders": rules,
        "errors": errors,
    }


# ==============================================================================
# Google Calendar Sync (OAuth v3 API or SSRF-safe .ics URL)
# ==============================================================================


def get_calendar_sync_config() -> Dict[str, Any]:
    raw = db_get_config("google_calendar_sync", default={})
    if not isinstance(raw, dict):
        return {}
    return {
        "ics_url": str(raw.get("ics_url") or ""),
        "last_synced_at": raw.get("last_synced_at"),
        "last_synced_count": int(raw.get("last_synced_count") or 0),
        "last_error": raw.get("last_error"),
    }


def save_calendar_sync_config(ics_url: str) -> Dict[str, Any]:
    cleaned = (ics_url or "").strip()
    if cleaned:
        from v2.backend.routers.projects import validate_project_url

        cleaned = validate_project_url(cleaned, require_dns=False, allow_loopback_probe=False)
        if not cleaned.lower().startswith("https://"):
            raise ValueError("Google Calendar iCal feed URL must use https://")
    cur = get_calendar_sync_config()
    cur["ics_url"] = cleaned
    db_set_config("google_calendar_sync", cur)
    return cur


def _upsert_timetable_events(items: List[Dict[str, Any]]) -> int:
    if not items:
        return 0
    now_iso = now_ist().isoformat()
    with run_sync_db() as session:
        for ev in items:
            stmt = (
                pg_insert(TimetableEvent)
                .values(
                    id=ev["id"],
                    title=ev["title"][:500],
                    course_code=ev.get("course_code"),
                    category=ev.get("category", "other"),
                    color=ev.get("color", "#6ea8fe"),
                    day_of_week=ev["day_of_week"],
                    event_date=ev["event_date"],
                    start_minutes=ev["start_minutes"],
                    end_minutes=ev["end_minutes"],
                    is_recurring=False,
                    recurrence_rule=None,
                    location=ev.get("location"),
                    instructor=None,
                    notes=ev.get("notes"),
                    created_at=now_iso,
                    updated_at=now_iso,
                )
                .on_conflict_do_update(
                    index_elements=["id"],
                    set_={
                        "title": ev["title"][:500],
                        "day_of_week": ev["day_of_week"],
                        "event_date": ev["event_date"],
                        "start_minutes": ev["start_minutes"],
                        "end_minutes": ev["end_minutes"],
                        "location": ev.get("location"),
                        "notes": ev.get("notes"),
                        "updated_at": now_iso,
                    },
                )
            )
            session.execute(stmt)
    return len(items)


def _parse_ics_dt(raw: str) -> Optional[datetime]:
    val = (raw or "").strip()
    if not val:
        return None
    if re.fullmatch(r"\d{8}", val):
        dt = datetime.strptime(val, "%Y%m%d").replace(tzinfo=IST)
        return dt
    if val.endswith("Z"):
        try:
            return datetime.strptime(val, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).astimezone(IST)
        except ValueError:
            return None
    try:
        return datetime.strptime(val, "%Y%m%dT%H%M%S").replace(tzinfo=IST)
    except ValueError:
        return None


def _clamp_event_minutes(start_mins: int, end_mins: int) -> Tuple[int, int]:
    """Clamps start and end minutes within [0, 1439] and [start+1, 1440] for DB check constraints."""
    s = max(0, min(1439, int(start_mins)))
    e = max(s + 1, min(1440, int(end_mins)))
    return s, e


def _parse_ics_events(ics_text: str) -> List[Dict[str, Any]]:
    unfolded = re.sub(r"\r?\n[ \t]", "", ics_text or "")
    events: List[Dict[str, Any]] = []
    cur: Optional[Dict[str, str]] = None
    for line in unfolded.splitlines():
        if line == "BEGIN:VEVENT":
            cur = {}
            continue
        if line == "END:VEVENT" and cur is not None:
            summary = cur.get("SUMMARY", "").strip()
            dt_start = _parse_ics_dt(cur.get("DTSTART", ""))
            dt_end = _parse_ics_dt(cur.get("DTEND", ""))
            if summary and dt_start:
                if not dt_end or dt_end <= dt_start:
                    dt_end = dt_start + timedelta(minutes=60)
                start_mins = dt_start.hour * 60 + dt_start.minute
                end_mins = dt_end.hour * 60 + dt_end.minute
                if dt_end.date() > dt_start.date() or end_mins <= start_mins:
                    end_mins = min(1440, max(start_mins + 30, 1439))
                if start_mins == 0 and end_mins >= 1439:
                    start_mins, end_mins = 540, 600
                start_m, end_m = _clamp_event_minutes(start_mins, end_mins)
                uid_seed = cur.get("UID") or f"{summary}-{dt_start.isoformat()}"
                ev_id = f"gcal-{hashlib.sha256(uid_seed.encode('utf-8')).hexdigest()[:14]}"
                events.append(
                    {
                        "id": ev_id,
                        "title": summary,
                        "day_of_week": dt_start.weekday(),
                        "event_date": dt_start.strftime("%Y-%m-%d"),
                        "start_minutes": start_m,
                        "end_minutes": end_m,
                        "location": cur.get("LOCATION") or None,
                        "notes": "Synced from Google Calendar (.ics)",
                        "color": "#6ea8fe",
                    }
                )
            cur = None
            continue
        if cur is not None and ":" in line:
            key_part, val_part = line.split(":", 1)
            base_key = key_part.split(";", 1)[0].upper()
            cur[base_key] = val_part.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";")
    return events[:200]


async def sync_google_calendar() -> Dict[str, Any]:
    """Imports upcoming events from Google Calendar OAuth API or configured SSRF-safe .ics URL."""
    access_tok = await get_valid_google_access_token()
    cfg = get_calendar_sync_config()
    parsed_events: List[Dict[str, Any]] = []
    source = "none"

    if access_tok:
        source = "oauth"
        now = now_ist()
        time_min = (now - timedelta(days=7)).isoformat()
        time_max = (now + timedelta(days=30)).isoformat()
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.get(
                "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                headers={"Authorization": f"Bearer {access_tok}"},
                params={
                    "timeMin": time_min,
                    "timeMax": time_max,
                    "singleEvents": "true",
                    "orderBy": "startTime",
                    "maxResults": 150,
                },
            )
            if res.status_code != 200:
                raise RuntimeError(f"Google Calendar API error ({res.status_code})")
            for item in res.json().get("items") or []:
                summary = str(item.get("summary") or "").strip()
                start_obj = item.get("start") or {}
                end_obj = item.get("end") or {}
                s_raw = start_obj.get("dateTime") or start_obj.get("date")
                e_raw = end_obj.get("dateTime") or end_obj.get("date")
                if not summary or not s_raw:
                    continue
                if len(s_raw) == 10:
                    dt_s = datetime.strptime(s_raw, "%Y-%m-%d").replace(hour=9, tzinfo=IST)
                    dt_e = dt_s + timedelta(hours=1)
                else:
                    dt_s = datetime.fromisoformat(s_raw.replace("Z", "+00:00")).astimezone(IST)
                    dt_e = (
                        datetime.fromisoformat(e_raw.replace("Z", "+00:00")).astimezone(IST)
                        if e_raw
                        else dt_s + timedelta(hours=1)
                    )
                start_m = dt_s.hour * 60 + dt_s.minute
                end_m = dt_e.hour * 60 + dt_e.minute
                if dt_e.date() > dt_s.date() or end_m <= start_m:
                    end_m = min(1440, start_m + 60)
                gid = str(item.get("id") or f"{summary}-{s_raw}")
                clamped_s, clamped_e = _clamp_event_minutes(start_m, end_m)
                parsed_events.append(
                    {
                        "id": f"gcal-{hashlib.sha256(gid.encode('utf-8')).hexdigest()[:14]}",
                        "title": summary,
                        "day_of_week": dt_s.weekday(),
                        "event_date": dt_s.strftime("%Y-%m-%d"),
                        "start_minutes": clamped_s,
                        "end_minutes": clamped_e,
                        "location": str(item.get("location") or "").strip() or None,
                        "notes": "Synced from Google Calendar",
                        "color": "#6ea8fe",
                    }
                )
    elif cfg.get("ics_url"):
        source = "ics_url"
        from v2.backend.routers.projects import (
            _PinnedDNSTransport,
            validate_project_url_with_pinned_ip,
        )

        safe_url, pinned_ip, orig_host = validate_project_url_with_pinned_ip(
            cfg["ics_url"], require_dns=True, allow_loopback_probe=False
        )
        transport = _PinnedDNSTransport(pinned_ip, orig_host) if pinned_ip else None
        async with httpx.AsyncClient(
            timeout=12.0, follow_redirects=False, transport=transport
        ) as client:
            res = await client.get(safe_url)
            if res.status_code != 200:
                raise RuntimeError(f"Calendar feed returned HTTP {res.status_code}")
            parsed_events = _parse_ics_events(res.text)
    else:
        raise ValueError("Connect Google OAuth or provide a Google Calendar .ics feed URL first")

    imported = _upsert_timetable_events(parsed_events)
    cfg["last_synced_at"] = now_ist().isoformat()
    cfg["last_synced_count"] = imported
    cfg["last_error"] = None
    db_set_config("google_calendar_sync", cfg)
    return {"synced_events": imported, "source": source}


def get_unified_integrations_status() -> Dict[str, Any]:
    """Returns secret-free status across Gmail, Google Calendar, and Google Drive connections."""
    oauth_cfg = get_google_oauth_client()
    token = db_get_inbox_token("primary")
    scopes = str((token or {}).get("scopes") or "")
    oauth_connected = bool(token and token.get("access_token"))
    account_meta = db_get_config("google_connected_account", default={}) or {}
    email_status = get_email_service_status()
    cal_cfg = get_calendar_sync_config()
    drive_folders = list_drive_sync_folders()

    return {
        "oauth_configured": oauth_cfg is not None,
        "oauth_client_id": oauth_cfg["client_id"] if oauth_cfg else "",
        "oauth_connected": oauth_connected,
        "account_email": account_meta.get("email") or email_status.get("email_address") or "",
        "gmail": {
            "connected": bool(email_status.get("connected")),
            "mode": email_status.get("mode", "none"),
            "email_address": email_status.get("email_address"),
            "last_synced": email_status.get("last_synced"),
            "oauth_scope": "gmail.readonly" in scopes or oauth_connected,
        },
        "calendar": {
            "connected": oauth_connected or bool(cal_cfg.get("ics_url")),
            "oauth_scope": "calendar.readonly" in scopes,
            "ics_url": cal_cfg.get("ics_url", ""),
            "omnidash_feed_path": "/calendar.ics",
            "last_synced_at": cal_cfg.get("last_synced_at"),
            "last_synced_count": cal_cfg.get("last_synced_count", 0),
        },
        "drive": {
            "connected": oauth_connected,
            "oauth_scope": "drive.readonly" in scopes,
            "folders": drive_folders,
        },
    }
