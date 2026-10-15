"""
Course Attendance Service.
Calculates course attendance metrics, warning states, and classes you can still miss.
Integrates with ntfy push alerts when attendance drops near or below the 75% cutoff.
"""

from datetime import datetime
import logging
from typing import Dict, Any, List, Optional

from backend.core.timeutil import IST
from backend.services.config import load_courses
from backend.services.db import (
    db_log_attendance,
    db_toggle_attendance,
    db_delete_attendance,
    db_get_attendance_records,
    db_get_attendance_counts_by_course,
    db_update_course_baseline,
)
from backend.services.notify import send_notification

logger = logging.getLogger("omnidash.attendance")


def calculate_attendance_stats(
    attended: int, missed: int, threshold_pct: float = 75.0
) -> Dict[str, Any]:
    """Calculates attendance stats, percentage, can_miss / must_attend counts and status."""
    total = attended + missed
    t_ratio = threshold_pct / 100.0

    if total == 0:
        pct = 100.0
        can_miss = 0
        must_attend = 0
        status = "safe"
    else:
        pct = round((attended / total) * 100, 1)
        if pct >= threshold_pct:
            can_miss = max(0, int((attended / t_ratio) - total))
            must_attend = 0
            status = "warning" if (pct <= 78.0 or can_miss <= 1) else "safe"
        else:
            can_miss = 0
            must_attend = max(1, int(((t_ratio * total - attended) / (1 - t_ratio)) + 0.9999))
            status = "critical"

    return {
        "attended": attended,
        "missed": missed,
        "total": total,
        "percentage": pct,
        "can_miss": can_miss,
        "must_attend": must_attend,
        "status": status,
        "is_warning": status == "warning",
        "is_critical": status == "critical",
    }


def get_attendance_summary(threshold_pct: float = 75.0) -> Dict[str, Any]:
    """
    Computes attendance aggregation per course and overall system totals.
    Calculates percentage, 'can_miss' allowance, 'must_attend' recovery targets,
    and threshold warning status.
    """
    courses = load_courses()
    logged_counts = db_get_attendance_counts_by_course()

    today_str = datetime.now(IST).strftime("%Y-%m-%d")
    today_records = db_get_attendance_records(date=today_str, limit=50)
    today_map = {f"{r['course_code']}_{r['slot_id']}": r["status"] for r in today_records}

    course_stats: Dict[str, Any] = {}
    tot_attended = 0
    tot_missed = 0
    low_courses = []

    all_codes = set(courses.keys()) | set(logged_counts.keys())
    for code in sorted(all_codes):
        c_info = courses.get(code, {})
        c_name = c_info.get("name", code)
        base_att = int(c_info.get("base_attended", 0))
        base_miss = int(c_info.get("base_missed", 0))

        log_data = logged_counts.get(code, {})
        logged_att = log_data.get("attended", 0)
        logged_miss = log_data.get("missed", 0)

        attended = base_att + logged_att
        missed = base_miss + logged_miss

        tot_attended += attended
        tot_missed += missed

        stat = calculate_attendance_stats(attended, missed, threshold_pct=threshold_pct)
        if stat["is_warning"] or stat["is_critical"]:
            low_courses.append({
                "code": code,
                "name": c_name,
                "percentage": stat["percentage"],
                "can_miss": stat["can_miss"],
                "must_attend": stat["must_attend"],
                "status": stat["status"],
            })

        course_stats[code] = {
            "code": code,
            "name": c_name,
            "url": c_info.get("url", ""),
            **stat,
        }

    overall_total = tot_attended + tot_missed
    overall_pct = round((tot_attended / overall_total) * 100, 1) if overall_total > 0 else 100.0

    return {
        "threshold_pct": threshold_pct,
        "courses": course_stats,
        "overall": {
            "attended": tot_attended,
            "missed": tot_missed,
            "total": overall_total,
            "percentage": overall_pct,
            "has_warnings": len(low_courses) > 0,
        },
        "low_courses": low_courses,
        "today_logs": today_map,
        "today_date": today_str,
    }


def check_attendance_and_notify(threshold_pct: float = 75.0) -> List[Dict[str, Any]]:
    """
    Checks if any course has dropped near or below 75% attendance and dispatches
    an ntfy warning alert.
    """
    summary = get_attendance_summary(threshold_pct=threshold_pct)
    notified = []

    for item in summary.get("low_courses", []):
        code = item["code"]
        pct = item["percentage"]
        status = item["status"]
        can_miss = item["can_miss"]
        must_attend = item["must_attend"]

        stats = summary["courses"].get(code, {})
        total = stats.get("total", 0)
        attended = stats.get("attended", 0)

        if status == "critical":
            title = f"🚨 Attendance Critical: {code}"
            msg = (
                f"{code} attendance has dropped to {pct}% ({attended}/{total} classes held), "
                f"falling below the 75% threshold! You must attend the next {must_attend} classes to recover."
            )
            priority = 4
            tags = ["warning", "rotating_light", "mortarboard"]
            dedupe_key = f"att-crit-{code}-{int(pct)}-{total}"
        else:
            title = f"⚠️ Attendance Warning: {code}"
            msg = (
                f"{code} attendance is near the 75% cutoff at {pct}% ({attended}/{total} classes held). "
                f"You can only miss {can_miss} more class{'es' if can_miss != 1 else ''}!"
            )
            priority = 3
            tags = ["warning", "mortarboard"]
            dedupe_key = f"att-warn-{code}-{int(pct)}-{total}"

        sent = send_notification(
            title=title,
            message=msg,
            category="attendance",
            priority=priority,
            tags=tags,
            dedupe_key=dedupe_key,
        )
        if sent:
            notified.append(item)

    return notified


def log_attendance(
    course_code: str,
    date: Optional[str] = None,
    slot_id: Optional[str] = None,
    status: str = "attended",
    notes: str = "",
) -> Dict[str, Any]:
    """Logs attendance and checks for 75% threshold warnings."""
    if not date:
        date = datetime.now(IST).strftime("%Y-%m-%d")
    if not slot_id:
        slot_id = "manual"

    rec = db_log_attendance(
        course_code=course_code,
        date=date,
        slot_id=slot_id,
        status=status,
        notes=notes,
    )
    check_attendance_and_notify()
    summary = get_attendance_summary()
    return {
        "status": "success",
        "record": rec,
        "course_stats": summary["courses"].get(course_code, {}),
        "summary": summary,
    }


def toggle_attendance(
    course_code: str,
    date: Optional[str] = None,
    slot_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Toggles attendance for a slot and returns the updated status."""
    if not date:
        date = datetime.now(IST).strftime("%Y-%m-%d")
    if not slot_id:
        slot_id = "manual"

    rec = db_toggle_attendance(course_code=course_code, date=date, slot_id=slot_id)
    check_attendance_and_notify()
    summary = get_attendance_summary()
    return {
        "status": "success",
        "record": rec,
        "course_stats": summary["courses"].get(course_code, {}),
        "summary": summary,
    }


def delete_attendance(
    course_code: Optional[str] = None,
    date: Optional[str] = None,
    slot_id: Optional[str] = None,
    record_id: Optional[str] = None,
) -> bool:
    """Deletes an attendance record."""
    return db_delete_attendance(
        course_code=course_code,
        date=date,
        slot_id=slot_id,
        record_id=record_id,
    )


def update_course_baseline(
    course_code: str,
    base_attended: int,
    base_missed: int,
) -> Dict[str, Any]:
    """Updates baseline numbers for a course."""
    db_update_course_baseline(course_code, base_attended, base_missed)
    check_attendance_and_notify()
    summary = get_attendance_summary()
    return {
        "status": "success",
        "course_stats": summary["courses"].get(course_code, {}),
        "summary": summary,
    }
