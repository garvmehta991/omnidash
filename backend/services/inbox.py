"""
Gmail Inbox Connector Service (Phase 6)
Read-only event extractor for Gmail messages.
Retrieves event/deadline candidates, guesses dates and courses, and surfaces
one-tap 'Save to Schedule' rows on the dashboard.
"""

from datetime import datetime, timedelta
import json
import logging
import os
import re
import urllib.parse
import uuid
from typing import Dict, List, Any, Optional, Tuple
import requests

from backend.core.config import settings
from backend.core.timeutil import now_ist, IST
from backend.services.config import load_courses, load_deadlines, save_deadlines
from backend.services.capture import _extract_course, _parse_due_date_time
from backend.services.db import (
    db_save_inbox_token,
    db_get_inbox_token,
    db_delete_inbox_token,
    db_save_inbox_item,
    db_list_inbox_items,
    db_get_inbox_item,
    db_update_inbox_item_status,
)

logger = logging.getLogger("omnidash.inbox")

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GMAIL_MESSAGES_API = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token"
GOOGLE_AUTH_URI = "https://accounts.google.com/o/oauth2/v2/auth"


def _get_credentials_path() -> Optional[str]:
    """Resolves path to client_secret.json / credentials.json."""
    custom_path = os.environ.get("OMNIDASH_GMAIL_CREDENTIALS")
    if custom_path and os.path.exists(custom_path):
        return os.path.abspath(custom_path)

    candidates = [
        os.path.join(settings.RUNTIME_DIR, "gmail_credentials.json"),
        os.path.join(settings.DATA_DIR, "gmail_credentials.json"),
        os.path.join(settings.PROJECT_ROOT, "credentials.json"),
        os.path.join(settings.PROJECT_ROOT, "client_secret.json"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def get_oauth_config() -> Optional[Dict[str, Any]]:
    """Loads client_id and client_secret from configured credentials file or env."""
    client_id = os.environ.get("OMNIDASH_GMAIL_CLIENT_ID")
    client_secret = os.environ.get("OMNIDASH_GMAIL_CLIENT_SECRET")
    if client_id and client_secret:
        return {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": GOOGLE_AUTH_URI,
            "token_uri": GOOGLE_TOKEN_URI,
        }

    path = _get_credentials_path()
    if not path:
        return None

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            info = data.get("installed") or data.get("web") or data
            return {
                "client_id": info.get("client_id"),
                "client_secret": info.get("client_secret"),
                "auth_uri": info.get("auth_uri", GOOGLE_AUTH_URI),
                "token_uri": info.get("token_uri", GOOGLE_TOKEN_URI),
            }
    except Exception as e:
        logger.warning("Could not read OAuth credentials file %s: %s", path, e)
        return None


def is_inbox_configured() -> bool:
    """Returns True if OAuth client credentials (client_id + client_secret) are available."""
    return get_oauth_config() is not None


def is_inbox_connected() -> bool:
    """Returns True if a valid token is stored in the database."""
    token = db_get_inbox_token()
    return bool(token and token.get("access_token"))


def get_oauth_authorization_url(redirect_uri: str) -> Optional[str]:
    """Generates the Google OAuth consent screen URL requesting strictly read-only access."""
    cfg = get_oauth_config()
    if not cfg or not cfg.get("client_id"):
        return None

    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GMAIL_READONLY_SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
    }
    return f"{cfg.get('auth_uri', GOOGLE_AUTH_URI)}?{urllib.parse.urlencode(params)}"


def exchange_code_for_tokens(code: str, redirect_uri: str) -> Tuple[bool, str]:
    """Exchanges authorization code for access and refresh tokens, saving to SQLite."""
    cfg = get_oauth_config()
    if not cfg:
        return False, "OAuth client credentials not configured"

    payload = {
        "code": code,
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }

    try:
        res = requests.post(cfg.get("token_uri", GOOGLE_TOKEN_URI), data=payload, timeout=10)
        data = res.json()
        if res.status_code != 200:
            err = data.get("error_description") or data.get("error", "Failed to exchange code")
            return False, err

        token_data = {
            "access_token": data["access_token"],
            "refresh_token": data.get("refresh_token", ""),
            "token_expiry": (datetime.now() + timedelta(seconds=data.get("expires_in", 3600))).isoformat(),
            "scopes": data.get("scope", GMAIL_READONLY_SCOPE),
        }
        db_save_inbox_token(token_data)
        return True, "Gmail connected successfully"
    except Exception as e:
        logger.error("Token exchange failed: %s", e)
        return False, str(e)


def get_valid_access_token() -> Optional[str]:
    """Retrieves access token, refreshing it automatically if expired."""
    token = db_get_inbox_token()
    if not token or not token.get("access_token"):
        return None

    # Check if expired
    expiry_str = token.get("token_expiry")
    if expiry_str:
        try:
            expiry_dt = datetime.fromisoformat(expiry_str)
            if datetime.now() > expiry_dt - timedelta(minutes=2):
                # Refresh needed
                return _refresh_access_token(token.get("refresh_token"))
        except Exception:
            pass

    return token.get("access_token")


def _refresh_access_token(refresh_token: Optional[str]) -> Optional[str]:
    """Refreshes the OAuth access token using the stored refresh_token."""
    if not refresh_token:
        logger.warning("No refresh token available to refresh access token")
        return None

    cfg = get_oauth_config()
    if not cfg:
        return None

    payload = {
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }

    try:
        res = requests.post(cfg.get("token_uri", GOOGLE_TOKEN_URI), data=payload, timeout=10)
        data = res.json()
        if res.status_code == 200 and "access_token" in data:
            new_token = {
                "access_token": data["access_token"],
                "refresh_token": refresh_token,
                "token_expiry": (datetime.now() + timedelta(seconds=data.get("expires_in", 3600))).isoformat(),
                "scopes": data.get("scope", GMAIL_READONLY_SCOPE),
            }
            db_save_inbox_token(new_token)
            return data["access_token"]
        logger.error("Failed to refresh token: %s", data)
    except Exception as e:
        logger.error("Token refresh exception: %s", e)

    return None


def sync_gmail_inbox(days_back: int = 7, max_results: int = 20) -> Tuple[bool, Dict[str, Any]]:
    """
    Fetches the last N messages matching event keywords from Gmail API,
    heuristically extracts date and course, and persists them into inbox_items.
    """
    access_token = get_valid_access_token()
    if not access_token:
        return False, {"error": "not_authenticated", "message": "Gmail account not connected"}

    # Gmail search query: after:<7d_ago> (deadline OR exam OR submission OR test OR "quiz" OR "assignment" OR "intern" OR "interview" OR "oa" OR "shortlist")
    after_date = (datetime.now() - timedelta(days=days_back)).strftime("%Y/%m/%d")
    q = (
        f'after:{after_date} '
        '(deadline OR exam OR submission OR test OR quiz OR assignment OR intern OR interview OR oa OR shortlist)'
    )

    headers = {"Authorization": f"Bearer {access_token}"}
    params = {"q": q, "maxResults": max_results}

    try:
        res = requests.get(GMAIL_MESSAGES_API, headers=headers, params=params, timeout=10)
        if res.status_code != 200:
            return False, {"error": "api_error", "message": f"Gmail API error {res.status_code}: {res.text}"}

        data = res.json()
        messages = data.get("messages", [])
        if not messages:
            return True, {"synced": 0, "new": 0, "message": "No matching messages found"}

        courses = load_courses()
        new_count = 0

        for m in messages:
            msg_id = m.get("id")
            if not msg_id:
                continue

            # Fetch metadata
            msg_url = f"{GMAIL_MESSAGES_API}/{msg_id}?format=metadata&metadataHeaders=Subject&metadataHeaders=From&metadataHeaders=Date"
            m_res = requests.get(msg_url, headers=headers, timeout=8)
            if m_res.status_code != 200:
                continue

            m_data = m_res.json()
            snippet = m_data.get("snippet", "")
            headers_list = m_data.get("payload", {}).get("headers", [])
            header_map = {h.get("name", "").lower(): h.get("value", "") for h in headers_list}

            subject = header_map.get("subject", "Academic / Career Event")
            sender = header_map.get("from", "")

            # Heuristics: extract course & due date from subject + snippet
            full_text = f"{subject} {snippet}"
            detected_course, clean_text = _extract_course(full_text, courses)
            guessed_date, _ = _parse_due_date_time(clean_text)

            if not guessed_date:
                # Default fallback: 3 days from now at 23:59 IST
                fallback_dt = now_ist() + timedelta(days=3)
                guessed_date = fallback_dt.strftime("%Y-%m-%dT23:59:00+05:30")

            item = {
                "id": str(uuid.uuid4().hex[:12]),
                "msg_id": msg_id,
                "subject": subject,
                "sender": sender,
                "snippet": snippet,
                "guessed_date": guessed_date,
                "course": detected_course,
                "status": "pending",
            }

            if db_save_inbox_item(item):
                new_count += 1

        return True, {
            "synced": len(messages),
            "new": new_count,
            "message": f"Synced {len(messages)} messages ({new_count} new)"
        }
    except Exception as e:
        logger.error("Gmail sync failed: %s", e)
        return False, {"error": "sync_failed", "message": str(e)}


def save_inbox_candidate_to_deadlines(item_id: str) -> Tuple[bool, str]:
    """Converts an inbox candidate into an academic deadline and marks it 'saved'."""
    item = db_get_inbox_item(item_id)
    if not item:
        return False, "Item not found"

    deadlines = load_deadlines(max_completed_age_days=None)
    dl_id = str(uuid.uuid4().hex[:8])
    due_date = item.get("guessed_date") or (now_ist() + timedelta(days=3)).strftime("%Y-%m-%dT23:59:00+05:30")

    new_deadline = {
        "id": dl_id,
        "title": item.get("subject", "Email Event"),
        "course": item.get("course", ""),
        "due_date": due_date,
        "completed": False,
        "completed_at": None,
    }

    deadlines.append(new_deadline)
    save_deadlines(deadlines)
    db_update_inbox_item_status(item_id, "saved")

    return True, f"Saved to schedule: {new_deadline['title']}"


def dismiss_inbox_candidate(item_id: str) -> Tuple[bool, str]:
    """Marks an inbox candidate as dismissed."""
    item = db_get_inbox_item(item_id)
    if not item:
        return False, "Item not found"

    db_update_inbox_item_status(item_id, "dismissed")
    return True, "Item dismissed"
