"""
Weekly Digest Service (Mission E3).
Aggregates weekly metrics (XP gained, streak, focus time, CF solves, upcoming week, attendance)
and delivers an actionable Sunday summary via ntfy push notification.
"""

from datetime import timedelta
import logging
from typing import Dict, Any, List

from backend.core.timeutil import now_ist
from backend.services.timer import get_timer_summary
from backend.services.db import (
    db_get_ritual_history,
    db_calculate_ritual_streak,
)
from backend.services.codeforces import get_cf_stats
from backend.services.config import load_deadlines
from backend.services.contests import get_contest_data
from backend.services.attendance import get_attendance_summary
from backend.services.notify import send_notification

logger = logging.getLogger("omnidash.digest")


def compile_weekly_digest() -> Dict[str, Any]:
    """
    Compiles full performance metrics and upcoming commitments for the weekly review.
    Calculates XP gained across focus time, problem solves, and daily rituals.
    """
    now = now_ist()
    seven_days_ago = now - timedelta(days=7)
    seven_days_ahead = now + timedelta(days=7)

    # 1. Focus Timer metrics (last 7 days)
    timer_sum = get_timer_summary("7d")
    focus_minutes = float(timer_sum.get("total_minutes", 0.0))
    focus_hours = float(timer_sum.get("total_hours", 0.0))
    focus_sessions = int(timer_sum.get("total_sessions", 0))

    # 2. Ritual & Streak metrics
    history = db_get_ritual_history()
    streak = db_calculate_ritual_streak()
    rituals_completed = 0
    curr_d = seven_days_ago.date()
    today_d = now.date()
    while curr_d <= today_d:
        d_str = curr_d.strftime("%Y-%m-%d")
        if history.get(d_str, False):
            rituals_completed += 1
        curr_d += timedelta(days=1)

    # 3. Codeforces Solves in the last 7 days
    cf_data = get_cf_stats()
    recent_solves = cf_data.get("recent_solves", [])
    recent_solves_7d: List[Dict[str, Any]] = []
    seven_days_ago_ts = int(seven_days_ago.timestamp())
    for s in recent_solves:
        raw_ts = s.get("timestamp") or 0
        if raw_ts >= seven_days_ago_ts:
            recent_solves_7d.append(s)
        elif not raw_ts:
            # Fallback if timestamp not explicitly present
            recent_solves_7d.append(s)

    # 4. XP Calculation formula
    # - 1 XP per minute of focus time
    # - 25 XP per completed daily ritual
    # - 30 XP per problem solved on Codeforces
    xp_focus = int(focus_minutes)
    xp_ritual = rituals_completed * 25
    xp_solves = len(recent_solves_7d) * 30
    total_xp = xp_focus + xp_ritual + xp_solves

    # 5. Upcoming Deadlines in the next 7 days
    all_deadlines = load_deadlines()
    upcoming_deadlines: List[Dict[str, Any]] = []
    now_date_str = now.strftime("%Y-%m-%d")
    ahead_date_str = seven_days_ahead.strftime("%Y-%m-%d")
    for dl in all_deadlines:
        if dl.get("completed", False):
            continue
        due = dl.get("due_date", "")
        if due:
            due_part = due.split(" ")[0]
            if now_date_str <= due_part <= ahead_date_str:
                upcoming_deadlines.append(dl)

    # 6. Upcoming Contests in the next 7 days
    contest_data = get_contest_data()
    upcoming_contests: List[Dict[str, Any]] = []
    now_ts = int(now.timestamp())
    ahead_ts = int(seven_days_ahead.timestamp())
    for c in contest_data.get("contests", []):
        start_ts = c.get("start_time_ts")
        if start_ts and now_ts <= start_ts <= ahead_ts:
            upcoming_contests.append(c)

    # 7. Attendance Health
    att_summary = get_attendance_summary()
    att_overall = att_summary.get("overall", {})
    att_warnings = att_summary.get("low_courses", [])

    return {
        "period": f"{seven_days_ago.strftime('%b %d')} - {now.strftime('%b %d')}",
        "xp": {
            "total": total_xp,
            "focus_xp": xp_focus,
            "ritual_xp": xp_ritual,
            "solves_xp": xp_solves,
        },
        "focus": {
            "minutes": focus_minutes,
            "hours": focus_hours,
            "sessions": focus_sessions,
        },
        "ritual": {
            "streak": streak,
            "completed_this_week": rituals_completed,
        },
        "codeforces": {
            "solves_count": len(recent_solves_7d),
            "solves": recent_solves_7d[:5],
            "rating": cf_data.get("rating", 0),
        },
        "upcoming": {
            "deadlines": upcoming_deadlines,
            "contests": upcoming_contests[:5],
        },
        "attendance": {
            "percentage": att_overall.get("percentage", 100.0),
            "warnings_count": len(att_warnings),
            "low_courses": att_warnings,
        },
    }


def format_digest_message(digest: Dict[str, Any]) -> str:
    """Formats compiled digest data into a compact, human-readable push message."""
    period = digest.get("period", "")
    xp_total = digest.get("xp", {}).get("total", 0)
    focus = digest.get("focus", {})
    ritual = digest.get("ritual", {})
    cf = digest.get("codeforces", {})
    upcoming = digest.get("upcoming", {})
    att = digest.get("attendance", {})

    lines = [
        f"📊 OmniDash Weekly Digest ({period})",
        "",
        f"⚡ +{xp_total} XP Gained",
        f"⏱️ Focus: {focus.get('hours', 0.0)}h ({int(focus.get('minutes', 0))}m, {focus.get('sessions', 0)} sessions)",
        f"🔥 Ritual Streak: {ritual.get('streak', 0)} days ({ritual.get('completed_this_week', 0)}/7 completed)",
        f"💻 Solves: {cf.get('solves_count', 0)} CF problems",
    ]

    dl_list = upcoming.get("deadlines", [])
    if dl_list:
        lines.append("")
        lines.append(f"🎯 Deadlines Next 7 Days ({len(dl_list)}):")
        for dl in dl_list[:4]:
            c_tag = f"[{dl.get('course')}] " if dl.get('course') else ""
            lines.append(f"• {c_tag}{dl.get('title', '')} (due {dl.get('due_date', '')})")

    cnt_list = upcoming.get("contests", [])
    if cnt_list:
        lines.append("")
        lines.append(f"⚔️ Contests Next 7 Days ({len(cnt_list)}):")
        for c in cnt_list[:3]:
            lines.append(f"• {c.get('name', '')} ({c.get('start_time_ist', '')})")

    pct = att.get("percentage", 100.0)
    warn_cnt = att.get("warnings_count", 0)
    lines.append("")
    lines.append(f"🎓 Attendance: {pct}%" + (f" ({warn_cnt} courses need recovery!)" if warn_cnt > 0 else " (All Safe)"))

    return "\n".join(lines)


def send_weekly_digest(force: bool = False) -> Dict[str, Any]:
    """
    Checks criteria and dispatches Sunday weekly digest push notification.
    Pass force=True to bypass the Sunday weekday check (useful for manual triggers or testing).
    """
    now = now_ist()
    is_sunday = now.weekday() == 6

    if not is_sunday and not force:
        return {
            "status": "skipped",
            "reason": f"Weekly digest only runs on Sundays (today is {now.strftime('%A')}). Use force=True to send anyway.",
        }

    digest = compile_weekly_digest()
    msg = format_digest_message(digest)

    # Deduplicate weekly: one digest per week number
    dedupe_key = f"weekly-digest-{now.strftime('%Y-%U')}"
    if force:
        dedupe_key += f"-force-{int(now.timestamp())}"

    sent = send_notification(
        title="📅 OmniDash Weekly Digest",
        message=msg,
        category="digest",
        priority=3,
        tags=["calendar", "trophy", "chart_with_upwards_trend"],
        dedupe_key=dedupe_key,
    )

    return {
        "status": "success" if sent else "already_sent_or_disabled",
        "sent": sent,
        "digest": digest,
        "message": msg,
    }
