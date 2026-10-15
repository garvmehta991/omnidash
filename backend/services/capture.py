"""
Phone Quick-Capture Service (Mission E3).
Parses single-line input from iOS Shortcuts, Android Tasker, widgets, or web modals
into academic deadlines, course attendance, or persistent quick notes.
"""

from datetime import datetime, timedelta
import logging
import os
import re
import uuid
from typing import Dict, Any, Optional, Tuple

from backend.core.config import settings
from backend.core.timeutil import now_ist
from backend.services.config import load_courses, load_deadlines, save_deadlines
from backend.services.attendance import log_attendance
from backend.services.db import db_add_quick_note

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

    return "", clean


def _parse_due_date_time(text: str) -> Tuple[Optional[str], str]:
    """
    Extracts due date and time from text (e.g. 'due tomorrow 5pm', 'due Friday 23:59').
    Returns (formatted_date_time_str, clean_title).
    """
    now = now_ist()
    clean = text
    target_date = None
    target_time = "23:59"

    # Match time: e.g. 5pm, 5:30pm, 17:00, 11:59pm
    time_match = re.search(r'\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b', clean, re.IGNORECASE)
    matched_time_str = None
    if time_match:
        hr = int(time_match.group(1))
        mn = int(time_match.group(2) or 0)
        ampm = (time_match.group(3) or "").lower()
        if ampm == "pm" and hr < 12:
            hr += 12
        elif ampm == "am" and hr == 12:
            hr = 0
        if 0 <= hr <= 23 and 0 <= mn <= 59:
            target_time = f"{hr:02d}:{mn:02d}"
            matched_time_str = time_match.group(0)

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

    # Check for explicit date like YYYY-MM-DD or MM-DD or DD/MM
    if not target_date:
        iso_match = re.search(r'\b(\d{4})-(\d{2})-(\d{2})\b', clean)
        if iso_match:
            try:
                target_date = datetime.strptime(iso_match.group(0), "%Y-%m-%d").date()
                clean = clean.replace(iso_match.group(0), "")
            except ValueError:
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
    """Appends quick note into Quick Notes.md inside Vault for easy desktop viewing."""
    try:
        vault_dir = settings.VAULT_DIR
        if not os.path.exists(vault_dir):
            os.makedirs(vault_dir, exist_ok=True)
        notes_path = os.path.join(vault_dir, "Quick Notes.md")
        now_str = now_ist().strftime("%Y-%m-%d %I:%M %p")
        with open(notes_path, "a", encoding="utf-8") as f:
            f.write(f"\n- **{now_str}**: {content.strip()}\n")
    except Exception as e:
        logger.warning("Could not append note to Vault: %s", e)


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
        c_type = "attendance"
        clean_text = re.sub(r'^(?:att|attendance)[:\s]+', '', raw, flags=re.IGNORECASE).strip()
    elif raw.lower().startswith("note:"):
        c_type = "note"
        clean_text = re.sub(r'^note[:\s]+', '', raw, flags=re.IGNORECASE).strip()

    # 2. Handle Attendance capture
    if c_type == "attendance":
        course_code, rem = _extract_course(clean_text, courses)
        status = "missed" if re.search(r'\b(missed|absent|skip)\b', rem, re.IGNORECASE) else "attended"
        if not course_code:
            # Try to grab the first word as course code
            parts = clean_text.split()
            if parts:
                course_code = parts[0].upper()
        if not course_code:
            return {"status": "error", "message": "Could not identify course code for attendance."}

        att_res = log_attendance(course_code=course_code, status=status)
        return {
            "status": "success",
            "type": "attendance",
            "item": att_res.get("record"),
            "course_stats": att_res.get("course_stats"),
            "message": f"Logged attendance for {course_code} ({status})",
        }

    # 3. Detect or handle Deadline capture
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

    # 4. Fallback: Save as Quick Note
    note_rec = db_add_quick_note(clean_text)
    append_vault_quick_note(clean_text)

    return {
        "status": "success",
        "type": "note",
        "item": note_rec,
        "message": f"Saved quick note: \"{clean_text[:40]}{'...' if len(clean_text) > 40 else ''}\"",
    }
