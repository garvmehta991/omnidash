"""
Calendar Service (RFC 5545 iCalendar generation).
Generates an .ics feed containing academic deadlines and upcoming programming contests
with VALARM reminders, stable UIDs, and UTC timestamps.
"""

from datetime import datetime, timezone, timedelta
import hashlib
import logging
from typing import Optional, List, Any

from v2.backend.core.config import settings
from v2.backend.services.config import load_deadlines
from v2.backend.services.contests import get_contest_data

logger = logging.getLogger("omnidash.calendar")


def _escape_text(text: Any) -> str:
    """Escapes characters in TEXT fields according to RFC 5545 §3.3.11."""
    if text is None:
        return ""
    s = str(text)
    s = s.replace("\\", "\\\\")
    s = s.replace(";", "\\;")
    s = s.replace(",", "\\,")
    s = s.replace("\r\n", "\\n").replace("\r", "\\n").replace("\n", "\\n")
    return s


def _fold_line(line: str, max_bytes: int = 75) -> str:
    """Folds a content line to max 75 octets per RFC 5545 §3.1."""
    line_bytes = line.encode("utf-8")
    if len(line_bytes) <= max_bytes:
        return line
    parts = []
    first = True
    while len(line_bytes) > (max_bytes if first else max_bytes - 1):
        limit = max_bytes if first else max_bytes - 1
        split_idx = limit
        while split_idx > 0:
            try:
                line_bytes[:split_idx].decode("utf-8")
                break
            except UnicodeDecodeError:
                split_idx -= 1
        if split_idx == 0:
            split_idx = limit
        chunk = line_bytes[:split_idx].decode("utf-8", errors="ignore")
        parts.append(chunk if first else " " + chunk)
        first = False
        line_bytes = line_bytes[split_idx:]
    if line_bytes:
        remainder = line_bytes.decode("utf-8", errors="ignore")
        parts.append(remainder if first else " " + remainder)
    return "\r\n".join(parts)


def _parse_due_date_to_utc(due_str: Optional[str]) -> Optional[datetime]:
    """Parses an ISO deadline string (typically IST) to a UTC datetime."""
    if not due_str:
        return None
    try:
        val = str(due_str).strip()
        if len(val) == 10 and "T" not in val:
            val += "T23:59:00"
        val = val.replace("Z", "+00:00")
        dt = datetime.fromisoformat(val)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=settings.IST)
        return dt.astimezone(timezone.utc)
    except Exception as e:
        logger.debug("Failed to parse deadline due date %r: %s", due_str, e)
        return None


def generate_calendar_ics(
    include_deadlines: bool = True,
    include_contests: bool = True,
) -> str:
    """Generates an RFC 5545 compliant iCalendar string (.ics)."""
    lines: List[str] = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//OmniDash//Academic & Competitive Programming Calendar//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:OmniDash Schedule",
        "X-WR-TIMEZONE:Asia/Kolkata",
        "X-WR-CALDESC:OmniDash Academic Deadlines & Competitive Programming Contests",
    ]

    now_utc = datetime.now(timezone.utc)
    dtstamp = now_utc.strftime("%Y%m%dT%H%M%SZ")

    if include_deadlines:
        try:
            deadlines = load_deadlines()
            for dl in deadlines:
                due_utc = _parse_due_date_to_utc(dl.get("due_date"))
                if not due_utc:
                    continue

                dl_id = dl.get("id") or str(int(due_utc.timestamp()))
                uid = f"deadline-{dl_id}@omnidash"
                dtstart = due_utc.strftime("%Y%m%dT%H%M%SZ")
                dtend = (due_utc + timedelta(minutes=30)).strftime("%Y%m%dT%H%M%SZ")

                course = dl.get("course") or ""
                title = dl.get("title") or "Academic Deadline"
                is_completed = bool(dl.get("completed"))

                if is_completed:
                    summary = f"[DONE] [{course}] {title}" if course else f"[DONE] {title}"
                    status = "COMPLETED"
                else:
                    summary = f"[{course}] {title}" if course else title
                    status = "CONFIRMED"

                desc_parts = []
                if course:
                    desc_parts.append(f"Course: {course}")
                desc_parts.append(f"Status: {'Completed' if is_completed else 'Pending'}")
                if dl.get("completed_at"):
                    desc_parts.append(f"Completed At: {dl.get('completed_at')}")
                description = "\\n".join(_escape_text(p) for p in desc_parts)

                lines.extend([
                    "BEGIN:VEVENT",
                    f"UID:{uid}",
                    f"DTSTAMP:{dtstamp}",
                    f"DTSTART:{dtstart}",
                    f"DTEND:{dtend}",
                    f"SUMMARY:{_escape_text(summary)}",
                    f"DESCRIPTION:{description}",
                    f"STATUS:{status}",
                    "CATEGORIES:ACADEMIC,DEADLINE",
                ])

                # Include reminders only for pending deadlines
                if not is_completed:
                    lines.extend([
                        "BEGIN:VALARM",
                        "ACTION:DISPLAY",
                        f"DESCRIPTION:Deadline in 24 hours: {_escape_text(summary)}",
                        "TRIGGER:-P1D",
                        "END:VALARM",
                        "BEGIN:VALARM",
                        "ACTION:DISPLAY",
                        f"DESCRIPTION:Deadline in 1 hour: {_escape_text(summary)}",
                        "TRIGGER:-PT1H",
                        "END:VALARM",
                    ])

                lines.append("END:VEVENT")
        except Exception as e:
            logger.error("Failed to generate deadline calendar events: %s", e)

    if include_contests:
        try:
            contest_data = get_contest_data()
            contests = contest_data.get("contests", [])
            for c in contests:
                start_epoch = c.get("start_epoch")
                duration = c.get("duration_seconds", 7200)
                if not start_epoch:
                    continue

                start_utc = datetime.fromtimestamp(start_epoch, tz=timezone.utc)
                end_utc = datetime.fromtimestamp(start_epoch + duration, tz=timezone.utc)
                dtstart = start_utc.strftime("%Y%m%dT%H%M%SZ")
                dtend = end_utc.strftime("%Y%m%dT%H%M%SZ")

                platform = c.get("platform") or "Contest"
                platform_id = c.get("platform_id") or "contest"
                name = c.get("name") or "Programming Contest"
                url = c.get("url") or ""
                duration_str = c.get("duration_str") or f"{duration // 3600}h"

                name_hash = hashlib.md5(name.encode("utf-8")).hexdigest()[:8]
                uid = f"contest-{platform_id}-{start_epoch}-{name_hash}@omnidash"
                summary = f"[{platform}] {name}"

                desc_parts = [
                    f"Platform: {platform}",
                    f"Duration: {duration_str}",
                ]
                if url:
                    desc_parts.append(f"URL: {url}")
                description = "\\n".join(_escape_text(p) for p in desc_parts)

                lines.extend([
                    "BEGIN:VEVENT",
                    f"UID:{uid}",
                    f"DTSTAMP:{dtstamp}",
                    f"DTSTART:{dtstart}",
                    f"DTEND:{dtend}",
                    f"SUMMARY:{_escape_text(summary)}",
                    f"DESCRIPTION:{description}",
                    "STATUS:CONFIRMED",
                    "CATEGORIES:COMPETITIVE PROGRAMMING,CONTEST",
                ])
                if url:
                    lines.append(f"URL:{_escape_text(url)}")

                # Contests reminders: 1 hour before and 15 minutes before
                lines.extend([
                    "BEGIN:VALARM",
                    "ACTION:DISPLAY",
                    f"DESCRIPTION:Contest starts in 1 hour: {_escape_text(summary)}",
                    "TRIGGER:-PT1H",
                    "END:VALARM",
                    "BEGIN:VALARM",
                    "ACTION:DISPLAY",
                    f"DESCRIPTION:Contest starts in 15 minutes: {_escape_text(summary)}",
                    "TRIGGER:-PT15M",
                    "END:VALARM",
                    "END:VEVENT",
                ])
        except Exception as e:
            logger.error("Failed to generate contest calendar events: %s", e)

    lines.append("END:VCALENDAR")

    folded_lines = [_fold_line(line) for line in lines]
    return "\r\n".join(folded_lines) + "\r\n"
