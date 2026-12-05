"""Tier 1 Feature Coverage E2E Suite (77 tests across F1-F11)."""

from __future__ import annotations

import datetime

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30), name="IST")


def now_ist() -> datetime.datetime:
    """Return current timezone-aware datetime in IST."""
    return datetime.datetime.now(IST)


def current_week_monday_ist() -> datetime.date:
    """Return the Monday date of the current IST week."""
    today = now_ist().date()
    return today - datetime.timedelta(days=today.weekday())


def day_iso_in_current_week(day_of_week: int, week_offset: int = 0) -> str:
    """Return YYYY-MM-DD for day_of_week (0=Mon..6=Sun) in current/offset IST week."""
    monday = current_week_monday_ist() + datetime.timedelta(weeks=week_offset)
    return (monday + datetime.timedelta(days=day_of_week)).isoformat()


def future_ist_iso(days: int = 0, hours: int = 0, minutes: int = 0) -> str:
    """Return an IST ISO-8601 timestamp offset from current IST time."""
    dt = now_ist() + datetime.timedelta(days=days, hours=hours, minutes=minutes)
    return dt.replace(microsecond=0).isoformat()


def past_ist_iso(days: int = 0, hours: int = 0, minutes: int = 0) -> str:
    """Return a past IST ISO-8601 timestamp offset from current IST time."""
    dt = now_ist() - datetime.timedelta(days=days, hours=hours, minutes=minutes)
    return dt.replace(microsecond=0).isoformat()
