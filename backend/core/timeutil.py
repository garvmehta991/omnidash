"""
OmniDash Core Time Utilities.
Centralizes timezone definitions, duration formatters, and timestamp helpers.
"""

from datetime import datetime, timezone, timedelta
from typing import Optional

# Single source of truth for Indian Standard Time (UTC+5:30)
IST = timezone(timedelta(hours=5, minutes=30))


def now_ist() -> datetime:
    """Returns the current datetime in IST."""
    return datetime.now(IST)


def now_ist_str(fmt: str = "%d %b %Y, %I:%M %p IST") -> str:
    """Formats current IST datetime to a human-readable string."""
    return datetime.now(IST).strftime(fmt)


def now_ist_iso() -> str:
    """Returns current ISO formatted datetime in IST."""
    return datetime.now(IST).isoformat()


def format_duration(seconds: int) -> str:
    """Formats duration in seconds to human readable 'Xh Ym' or 'Xd'."""
    if seconds <= 0:
        return "Unknown"
    hrs = seconds // 3600
    mins = (seconds % 3600) // 60
    days = hrs // 24
    hrs = hrs % 24
    if days > 0:
        return f"{days}d {hrs}h" if hrs > 0 else f"{days}d"
    if hrs > 0:
        return f"{hrs}h {mins}m" if mins > 0 else f"{hrs}h"
    return f"{mins}m"
