"""
Timer Sessions Service
Manages focus and pomodoro session history with SQLite as authoritative single source of truth.
"""

import logging
import time
import threading
from typing import List, Dict, Any, Optional

logger = logging.getLogger("omnidash.timer")
_timer_lock = threading.RLock()

from .db import (
    db_load_timer_sessions,
    db_add_timer_session,
    db_delete_timer_session,
    db_clear_all_timer_sessions,
)


def load_timer_sessions() -> List[Dict[str, Any]]:
    """Loads recorded timer sessions from SQLite WAL database (authoritative source)."""
    with _timer_lock:
        try:
            return db_load_timer_sessions()
        except Exception as e:
            logger.warning("SQLite db_load_timer_sessions error: %s", e)
            return []


def save_timer_sessions(sessions: List[Dict[str, Any]]) -> bool:
    """Synchronizes a list of timer sessions into SQLite."""
    with _timer_lock:
        try:
            db_clear_all_timer_sessions()
            for s in reversed(sessions):
                db_add_timer_session(s)
            return True
        except Exception as e:
            logger.error("Failed to sync timer sessions into SQLite: %s", e)
            return False


def add_timer_session(
    label: str,
    duration_ms: int,
    session_id: Optional[str] = None,
    timestamp: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    """Prepends a newly completed focus session to SQLite."""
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
    """Wipes all timer sessions atomically from SQLite."""
    with _timer_lock:
        return db_clear_all_timer_sessions()
