"""
Timer Sessions Service
Manages focus and pomodoro session history with SQLite as authoritative single source of truth.
"""

import logging
import time
import threading
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

from backend.core.timeutil import IST, now_ist
from backend.core.cache import TTLCache
from .db import (
    db_load_timer_sessions,
    db_add_timer_session,
    db_delete_timer_session,
    db_clear_all_timer_sessions,
)

logger = logging.getLogger("omnidash.timer")
_timer_lock = threading.RLock()
_timer_cache = TTLCache(default_ttl=30.0)


def invalidate_timer_cache():
    """Invalidates cached timer summaries."""
    _timer_cache.invalidate()


def get_timer_summary(range_str: str = "365d") -> Dict[str, Any]:
    """
    Computes per-day focus minutes and session counts for the requested range (default: last 365 days).
    Aggregates directly from SQLite with a 30s TTLCache.
    """
    cache_key = f"timer_summary_{range_str}"
    cached = _timer_cache.get(cache_key)
    if cached is not None:
        return cached

    days = 365
    if range_str.endswith("d"):
        try:
            days = max(1, int(range_str[:-1]))
        except ValueError:
            days = 365

    now = now_ist()
    today_date = now.date()
    start_date = today_date - timedelta(days=days - 1)

    sessions = load_timer_sessions()

    # Pre-populate chronological day map
    daily_map: Dict[str, Dict[str, Any]] = {}
    curr = start_date
    while curr <= today_date:
        d_str = curr.strftime("%Y-%m-%d")
        daily_map[d_str] = {"date": d_str, "minutes": 0, "sessions": 0}
        curr += timedelta(days=1)

    total_minutes = 0.0
    total_sessions = 0
    start_of_week = today_date - timedelta(days=today_date.weekday())  # Monday of current week
    this_week_minutes = 0.0

    for s in sessions:
        ts = s.get("timestamp", 0)
        dur_ms = s.get("duration_ms", 0)
        if not ts or dur_ms <= 0:
            continue
        try:
            dt = datetime.fromtimestamp(ts / 1000.0, tz=IST)
        except Exception:
            continue

        s_date = dt.date()
        if s_date < start_date or s_date > today_date:
            continue

        d_str = s_date.strftime("%Y-%m-%d")
        mins = dur_ms / 60000.0
        if d_str in daily_map:
            daily_map[d_str]["minutes"] = round(daily_map[d_str]["minutes"] + mins, 1)
            daily_map[d_str]["sessions"] += 1

        total_minutes += mins
        total_sessions += 1

        if s_date >= start_of_week:
            this_week_minutes += mins

    # Calculate current streak of active focus days
    streak = 0
    start_check = today_date if daily_map.get(today_date.strftime("%Y-%m-%d"), {}).get("minutes", 0) > 0 else (today_date - timedelta(days=1))
    while True:
        c_str = start_check.strftime("%Y-%m-%d")
        if daily_map.get(c_str, {}).get("minutes", 0) > 0:
            streak += 1
            start_check -= timedelta(days=1)
        else:
            break

    result: Dict[str, Any] = {
        "range": range_str,
        "days": list(daily_map.values()),
        "total_minutes": round(total_minutes, 1),
        "total_hours": round(total_minutes / 60.0, 1),
        "total_sessions": total_sessions,
        "this_week_minutes": round(this_week_minutes, 1),
        "streak_days": streak,
    }
    _timer_cache.set(cache_key, result)
    return result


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
            invalidate_timer_cache()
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
        invalidate_timer_cache()
    return new_session


def delete_timer_session(session_id: str) -> bool:
    """Removes a session by its ID from SQLite."""
    if not session_id:
        return False
    with _timer_lock:
        ok = db_delete_timer_session(session_id)
        if ok:
            invalidate_timer_cache()
        return ok


def clear_all_timer_sessions() -> bool:
    """Wipes all timer sessions atomically from SQLite."""
    with _timer_lock:
        ok = db_clear_all_timer_sessions()
        invalidate_timer_cache()
        return ok
