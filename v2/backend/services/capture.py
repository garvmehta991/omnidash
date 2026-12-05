"""
Phone Quick-Capture Service (Mission E3).
Parses single-line input from iOS Shortcuts, Android Tasker, widgets, or web modals
into academic deadlines, course attendance, or persistent quick notes.
"""

from datetime import datetime, timedelta
import logging
import re
import uuid
from typing import Dict, Any, Optional, Tuple

from v2.backend.core.timeutil import now_ist
from v2.backend.services.config import load_courses, load_deadlines, save_deadlines
from v2.backend.services.db import db_add_quick_note

logger = logging.getLogger("omnidash.capture")

WEEKDAYS = {
    "monday": 0, "mon": 0,
    "tuesday": 1, "tue": 1,
    "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3,
    "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}


COURSE_ALIASES = {
    "algorithms": "CSC-203",
    "algorithm": "CSC-203",
    "daa": "CSC-203",
    "design and analysis of algorithms": "CSC-203",
    "computer organization": "CSC-201",
    "computer architecture": "CSC-201",
    "coa": "CSC-201",
    "cryptography": "CST-107",
    "crypto": "CST-107",
    "network security": "CST-107",
    "numerical methods": "MAB-103",
    "numerical analysis": "MAB-103",
    "nm": "MAB-103",
    "optimisation models": "MSO-103",
    "optimization": "MSO-103",
    "omm": "MSO-103",
    "personality": "HSS-210",
    "psc": "HSS-210",
    "management": "MSI-101",
    "fom": "MSI-101",
}

MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _extract_course(text: str, available_courses: Dict[str, Any]) -> Tuple[str, str]:
    """Finds matching course code in text and returns (course_code, clean_text)."""
    clean = text
    # Check for explicit 'for <CODE>' or 'course: <CODE>'
    explicit = re.search(r'\b(?:for|course[:\s]+)\s*([A-Za-z]{2,4}[-\s]?\d{3})\b', clean, re.IGNORECASE)
    if explicit:
        code_cand = explicit.group(1).upper().replace(" ", "-")
        for c in available_courses.keys():
            if c.upper() == code_cand:
                clean = clean[:explicit.start()] + clean[explicit.end():]
                return c, clean.strip()

    # Search for known course codes in text
    for c in available_courses.keys():
        pattern = r'\b' + re.escape(c) + r'\b'
        if re.search(pattern, clean, re.IGNORECASE):
            clean = re.sub(pattern, '', clean, flags=re.IGNORECASE).strip()
            return c, clean

    # Search for full course names (e.g. "Design and Analysis of Algorithms")
    for c, info in available_courses.items():
        if isinstance(info, dict) and info.get("name"):
            name = info["name"].strip()
            if len(name) > 3:
                name_pattern = r'\b' + re.escape(name) + r'\b'
                if re.search(name_pattern, clean, re.IGNORECASE):
                    clean = re.sub(name_pattern, '', clean, flags=re.IGNORECASE).strip()
                    return c, clean

    # Search for aliases (e.g. "DAA", "Algorithms", "COA", "Crypto")
    for alias, mapped_code in COURSE_ALIASES.items():
        if mapped_code in available_courses:
            alias_pattern = r'\b' + re.escape(alias) + r'\b'
            if re.search(alias_pattern, clean, re.IGNORECASE):
                clean = re.sub(alias_pattern, '', clean, flags=re.IGNORECASE).strip()
                return mapped_code, clean

    return "", clean


def _parse_due_date_time(text: str, base_dt: Optional[datetime] = None) -> Tuple[Optional[str], str]:
    """
    Extracts due date and time from text (e.g. 'due tomorrow 5pm', 'due Friday 23:59',
    'due 28 Oct 11:59 pm', '28/10/2026 14:00').
    If base_dt is supplied, relative dates ('tomorrow', 'this Friday') are resolved
    relative to base_dt instead of wall-clock time.
    Returns (formatted_date_time_str, clean_title).
    """
    now = base_dt if base_dt is not None else now_ist()
    clean = text
    target_date = None
    target_time = "23:59"

    # Match time: e.g. 5pm, 5:30pm, 17:00, 11:59pm, 10:00 AM
    time_match = re.search(r'\b(\d{1,2}):(\d{2})(?:\s*(am|pm))?\b|\b(\d{1,2})\s*(am|pm)\b', clean, re.IGNORECASE)
    matched_time_str = None
    if time_match:
        try:
            if time_match.group(1):  # HH:MM with optional am/pm
                hr = int(time_match.group(1))
                mn = int(time_match.group(2))
                ampm = (time_match.group(3) or "").lower()
            else:  # HH am/pm
                hr = int(time_match.group(4))
                mn = 0
                ampm = (time_match.group(5) or "").lower()
            if ampm == "pm" and hr < 12:
                hr += 12
            elif ampm == "am" and hr == 12:
                hr = 0
            if 0 <= hr <= 23 and 0 <= mn <= 59:
                target_time = f"{hr:02d}:{mn:02d}"
                matched_time_str = time_match.group(0)
        except Exception:
            pass

    # Check for date keywords: today, tomorrow
    if re.search(r'\b(today|tonight)\b', clean, re.IGNORECASE):
        target_date = now.date()
        clean = re.sub(r'\b(today|tonight)\b', '', clean, flags=re.IGNORECASE)
    elif re.search(r'\b(tomorrow)\b', clean, re.IGNORECASE):
        target_date = (now + timedelta(days=1)).date()
        clean = re.sub(r'\b(tomorrow)\b', '', clean, flags=re.IGNORECASE)
    else:
        # Check weekdays
        for w_name, w_idx in WEEKDAYS.items():
            pattern = r'\b' + w_name + r'\b'
            if re.search(pattern, clean, re.IGNORECASE):
                days_ahead = (w_idx - now.weekday()) % 7
                if days_ahead == 0:
                    days_ahead = 7  # Next week's occurrence
                target_date = (now + timedelta(days=days_ahead)).date()
                clean = re.sub(pattern, '', clean, flags=re.IGNORECASE)
                break

    # Check textual dates: "28 Oct 2026", "28th October", "Oct 28"
    if not target_date:
        d_mon_match = re.search(
            r'\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*(?:\s*,?\s*(\d{4}))?\b',
            clean,
            re.IGNORECASE
        )
        if d_mon_match:
            try:
                day = int(d_mon_match.group(1))
                mon_str = d_mon_match.group(2).lower()[:3]
                mon = MONTH_MAP.get(mon_str, now.month)
                year = int(d_mon_match.group(3) or now.year)
                target_date = datetime(year, mon, day).date()
                clean = clean.replace(d_mon_match.group(0), "")
            except Exception:
                pass

    if not target_date:
        mon_d_match = re.search(
            r'\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?(?:\s*,?\s*(\d{4}))?\b',
            clean,
            re.IGNORECASE
        )
        if mon_d_match:
            try:
                mon_str = mon_d_match.group(1).lower()[:3]
                mon = MONTH_MAP.get(mon_str, now.month)
                day = int(mon_d_match.group(2))
                year = int(mon_d_match.group(3) or now.year)
                target_date = datetime(year, mon, day).date()
                clean = clean.replace(mon_d_match.group(0), "")
            except Exception:
                pass

    # Check for explicit date like YYYY-MM-DD
    if not target_date:
        iso_match = re.search(r'\b(\d{4})-(\d{2})-(\d{2})\b', clean)
        if iso_match:
            try:
                target_date = datetime.strptime(iso_match.group(0), "%Y-%m-%d").date()
                clean = clean.replace(iso_match.group(0), "")
            except ValueError:
                pass

    # Check for DD/MM/YYYY or DD-MM-YYYY or DD/MM
    if not target_date:
        dmy_match = re.search(r'\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{4}))?\b', clean)
        if dmy_match:
            try:
                d = int(dmy_match.group(1))
                m = int(dmy_match.group(2))
                y = int(dmy_match.group(3) or now.year)
                if 1 <= d <= 31 and 1 <= m <= 12:
                    target_date = datetime(y, m, d).date()
                    clean = clean.replace(dmy_match.group(0), "")
            except Exception:
                pass

    if matched_time_str:
        clean = clean.replace(matched_time_str, "")

    # Clean up triggers like 'due', 'by', 'at', 'on'
    clean = re.sub(r'\b(?:due|by|at|on)[:\s]*', ' ', clean, flags=re.IGNORECASE)
    clean = re.sub(r'\s+', ' ', clean).strip(' :-–,')

    if target_date:
        return f"{target_date.strftime('%Y-%m-%d')} {target_time}", clean

    return None, clean


def append_vault_quick_note(content: str) -> None:
    """Legacy helper kept for backward compatibility; vault file writing is disabled to prevent polluting user vault."""
    pass


def parse_and_capture(text: str, capture_type: Optional[str] = None) -> Dict[str, Any]:
    """
    Main entry point for single-line quick-capture.
    Detects and routes into deadlines, attendance logs, or quick notes.
    """
    raw = (text or "").strip()
    if not raw:
        return {"status": "error", "message": "Text payload is empty."}

    courses = load_courses()

    # 1. Check explicit prefixes
    c_type = (capture_type or "").lower().strip()
    clean_text = raw

    if raw.lower().startswith("dl:") or raw.lower().startswith("deadline:"):
        c_type = "deadline"
        clean_text = re.sub(r'^(?:dl|deadline)[:\s]+', '', raw, flags=re.IGNORECASE).strip()
    elif raw.lower().startswith("att:") or raw.lower().startswith("attendance:"):
        c_type = "note"
        clean_text = raw.strip()
    elif raw.lower().startswith("note:"):
        c_type = "note"
        clean_text = re.sub(r'^note[:\s]+', '', raw, flags=re.IGNORECASE).strip()

    # 2. Detect or handle Deadline capture
    is_deadline_intent = (
        c_type == "deadline"
        or re.search(r'\b(due|deadline|by tomorrow|by friday|by monday|by tonight)\b', clean_text, re.IGNORECASE)
    )

    if is_deadline_intent:
        course_code, rem = _extract_course(clean_text, courses)
        due_datetime, title = _parse_due_date_time(rem)

        if not due_datetime:
            # Default to tomorrow at 23:59 if no date was specified
            due_datetime = (now_ist() + timedelta(days=1)).strftime("%Y-%m-%d 23:59")

        if not title:
            title = rem or clean_text

        deadlines = load_deadlines(max_completed_age_days=None)
        new_dl = {
            "id": f"dl-{uuid.uuid4().hex[:12]}",
            "title": title,
            "course": course_code,
            "due_date": due_datetime,
            "completed": False,
            "completed_at": None,
        }
        deadlines.append(new_dl)
        save_deadlines(deadlines)

        msg_course = f" for {course_code}" if course_code else ""
        return {
            "status": "success",
            "type": "deadline",
            "item": new_dl,
            "message": f"Added deadline: {title}{msg_course} (Due {due_datetime})",
        }

    # 4. Fallback: Save as Quick Note in SQLite
    note_rec = db_add_quick_note(clean_text)

    return {
        "status": "success",
        "type": "note",
        "item": note_rec,
        "message": f"Saved quick note: \"{clean_text[:40]}{'...' if len(clean_text) > 40 else ''}\"",
    }
