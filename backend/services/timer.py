"""
Timer Sessions Service
Manages focus and pomodoro session history with atomic JSON persistence.
"""

import os
from backend.core.config import settings, USER_VAULT_DIR, DATA_DIR, PROJECT_ROOT
import json
import time
import threading
from typing import List, Dict, Any, Optional

_timer_lock = threading.RLock()


from .db import (
    db_load_timer_sessions,
    db_add_timer_session,
    db_delete_timer_session,
    db_clear_all_timer_sessions,
)


def load_timer_sessions() -> List[Dict[str, Any]]:
    """Loads recorded timer sessions from SQLite WAL database with JSON fallback recovery."""
    with _timer_lock:
        sessions = db_load_timer_sessions()
        if not sessions and os.path.exists(settings.TIMER_SESSIONS_FILE):
            try:
                with open(settings.TIMER_SESSIONS_FILE, "r", encoding="utf-8") as f:
                    fallback = json.load(f)
                if isinstance(fallback, list) and len(fallback) > 0:
                    for item in reversed(fallback):
                        db_add_timer_session({
                            "id": str(item.get("id", item.get("timestamp", int(time.time() * 1000)))),
                            "label": item.get("label", "Focus Session"),
                            "duration_ms": int(item.get("duration_ms", 0)),
                            "timestamp": int(item.get("timestamp", int(time.time() * 1000))),
                        })
                    sessions = db_load_timer_sessions()
            except Exception:
                pass
        return sessions


def save_timer_sessions(sessions: List[Dict[str, Any]]) -> bool:
    """Saves session list atomically to disk and synchronizes SQLite."""
    with _timer_lock:
        try:
            tmp_file = f"{settings.TIMER_SESSIONS_FILE}.tmp"
            with open(tmp_file, "w", encoding="utf-8") as f:
                json.dump(sessions, f, indent=2)
            os.replace(tmp_file, settings.TIMER_SESSIONS_FILE)
            return True
        except Exception:
            return False


def add_timer_session(
    label: str,
    duration_ms: int,
    session_id: Optional[str] = None,
    timestamp: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    """Prepends a newly completed focus session to SQLite and JSON history log."""
    if duration_ms <= 0:
        return None

    now_ms = int(timestamp) if timestamp else int(time.time() * 1000)
    sid = str(session_id) if session_id else f"{now_ms}_{time.time_ns() % 1000000}"
    new_session = {
        "id": sid,
        "label": label or "Focus Session",
        "duration_ms": int(duration_ms),
        "timestamp": now_ms,
    }

    with _timer_lock:
        db_add_timer_session(new_session)
    return new_session


def delete_timer_session(session_id: str) -> bool:
    """Removes a session by its ID from SQLite."""
    if not session_id:
        return False
    with _timer_lock:
        return db_delete_timer_session(session_id)


def clear_all_timer_sessions() -> bool:
    """Wipes all timer sessions atomically from SQLite and disk backup."""
    with _timer_lock:
        db_clear_all_timer_sessions()
        save_timer_sessions([])
        return True
