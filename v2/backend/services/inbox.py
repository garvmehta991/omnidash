"""
OmniDash Email & Inbox Event Connector Service (Phase 6)
Read-only event extractor for academic & career emails (Gmail API OAuth + IMAP SSL).
Retrieves event/deadline candidates, detects forwarded messages, parses dates and courses,
and surfaces one-tap 'Save to Schedule' rows on the dashboard.
"""

from datetime import datetime, timedelta, timezone
import base64
import email
from email.header import decode_header
import email.utils
import html
from html.parser import HTMLParser
import imaplib
import json
import logging
import os
import re
import shutil
import urllib.parse
import uuid
from typing import Dict, List, Any, Optional, Tuple
import requests
from werkzeug.utils import secure_filename

from v2.backend.core.config import settings
from v2.backend.core.crypto import decrypt_secret, encrypt_secret, is_encrypted_secret
from v2.backend.core.timeutil import now_ist, IST
from v2.backend.services.config import load_courses, load_deadlines, save_deadlines
from v2.backend.services.capture import _extract_course, _parse_due_date_time
from v2.backend.services.vault import format_bytes, get_vault_dir, is_vault_mounted, get_safe_vault_path, invalidate_vault_cache, ALLOWED_VAULT_EXTENSIONS
from v2.backend.services.db import (
    db_save_inbox_token,
    db_get_inbox_token,
    db_delete_inbox_token,
    db_save_inbox_item,
    db_get_existing_inbox_msg_ids,
    db_get_inbox_item,
    db_update_inbox_item_status,
    db_get_config,
    db_set_config,
)

logger = logging.getLogger("omnidash.inbox")


def _get_inbox_attachments_dir() -> str:
    att_dir = os.path.join(str(settings.RUNTIME_DIR), "inbox_attachments")
    os.makedirs(att_dir, exist_ok=True)
    return att_dir

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GMAIL_MESSAGES_API = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token"
GOOGLE_AUTH_URI = "https://accounts.google.com/o/oauth2/v2/auth"


class SafeEmailHTMLParser(HTMLParser):
    """
    Strict whitelist-based HTML sanitizer for rich email previews.
    Preserves text layout, paragraphs, tables, blockquotes, code, and bold/italic styling,
    while neutralizing scripts, iframes, styles, objects, and event handlers.
    Ensures all <a> links open safely in a new tab with noopener/noreferrer.
    """
    ALLOWED_TAGS = {
        'a', 'b', 'strong', 'i', 'em', 'u', 'p', 'br', 'div', 'span',
        'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'li',
        'table', 'thead', 'tbody', 'tr', 'th', 'td', 'blockquote',
        'pre', 'code', 'hr', 'font'
    }
    IGNORED_TAGS = {'script', 'style', 'head', 'title', 'iframe', 'object', 'embed', 'applet'}
    ALLOWED_ATTRS = {
        'a': {'href', 'title'},
        'span': {'style', 'class'},
        'div': {'style', 'class'},
        'p': {'style', 'class'},
        'td': {'style', 'class', 'colspan', 'rowspan', 'align'},
        'th': {'style', 'class', 'colspan', 'rowspan', 'align'},
        'table': {'style', 'class', 'border', 'cellpadding', 'cellspacing'},
        'font': {'color', 'size', 'face'},
    }

    def __init__(self):
        super().__init__()
        self.output = []
        self._ignore_depth = 0

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if t in self.IGNORED_TAGS:
            self._ignore_depth += 1
            return
        if self._ignore_depth > 0:
            return
        if t in self.ALLOWED_TAGS:
            clean_attrs = []
            allowed = self.ALLOWED_ATTRS.get(t, set())
            for name, val in attrs:
                name_l = name.lower()
                if name_l in allowed:
                    val_clean = (val or "").strip()
                    if name_l == 'href':
                        if not re.match(r'^(https?://|mailto:)', val_clean, re.I):
                            continue
                    elif name_l == 'style':
                        # Block CSS injection and script expressions
                        if re.search(r'(expression|javascript|behavior|url\s*\()', val_clean, re.I):
                            continue
                    clean_attrs.append(f'{name_l}="{html.escape(val_clean, quote=True)}"')
            if t == 'a':
                clean_attrs.append('target="_blank"')
                clean_attrs.append('rel="noopener noreferrer"')
                clean_attrs.append('class="email-link"')
            attr_str = (' ' + ' '.join(clean_attrs)) if clean_attrs else ''
            self.output.append(f'<{t}{attr_str}>')

    def handle_endtag(self, tag):
        t = tag.lower()
        if t in self.IGNORED_TAGS:
            if self._ignore_depth > 0:
                self._ignore_depth -= 1
            return
        if self._ignore_depth > 0:
            return
        if t in self.ALLOWED_TAGS and t not in ('br', 'hr'):
            self.output.append(f'</{t}>')

    def handle_data(self, data):
        if self._ignore_depth > 0:
            return
        # Auto-linkify plain text URLs inside HTML text nodes
        self.output.append(linkify_plain_text(data))

    def get_html(self) -> str:
        return ''.join(self.output)


def linkify_plain_text(text: str) -> str:
    """Escapes plain text and turns URLs into clickable, sandboxed links."""
    if not text:
        return ""
    escaped = html.escape(text)
    url_pattern = re.compile(
        r'(https?://[^\s<>"\'\)]+|mailto:[^\s<>"\'\)]+)',
        re.IGNORECASE
    )
    def _replace_url(match):
        url = match.group(1)
        trailing = ""
        while url and url[-1] in ('.', ',', ';', ':', '?', '!'):
            trailing = url[-1] + trailing
            url = url[:-1]
        return f'<a href="{url}" target="_blank" rel="noopener noreferrer" class="email-link">{url}</a>{trailing}'

    return url_pattern.sub(_replace_url, escaped)


def sanitize_email_html(raw_html: str) -> str:
    """Safely sanitizes raw email HTML for rendering in the dashboard preview modal."""
    if not raw_html:
        return ""
    parser = SafeEmailHTMLParser()
    try:
        parser.feed(raw_html)
        sanitized = parser.get_html().strip()
        return sanitized if sanitized else linkify_plain_text(_clean_html_to_text(raw_html))
    except Exception as e:
        logger.debug("HTML sanitization fallback: %s", e)
        return linkify_plain_text(_clean_html_to_text(raw_html))

EVENT_KEYWORDS = [
    # Academic deadlines & exams
    "deadline", "exam", "examination", "submission", "test", "quiz", "assignment",
    "project", "presentation", "midterm", "endterm", "viva", "lab", "practical",
    "evaluation", "hall ticket", "admit card", "commencement", "rescheduled", "postponed",
    "due date", "timetable", "schedule", "syllabus",
    # Career, internship & placements
    "intern", "internship", "interview", "oa", "shortlist", "assessment",
    "hiring", "recruitment", "drive", "challenge", "online assessment",
    "test link", "oa link", "google meet", "zoom", "teams", "venue", "slot",
    # Contests & hackathons
    "hackathon", "contest", "codeforces", "leetcode", "unstop", "icpc",
    "registration", "moodle", "classroom"
]

GMAIL_SEARCH_QUERY_TERMS = (
    "deadline OR exam OR submission OR test OR quiz OR assignment OR "
    "project OR presentation OR midterm OR endterm OR viva OR lab OR "
    "intern OR internship OR interview OR shortlist OR oa OR assessment OR "
    "challenge OR hiring OR recruitment OR drive OR schedule OR timetable OR "
    "hackathon OR contest OR evaluation OR registration"
)

NOISE_TRIGGERS = [
    "submission has been received",
    "submission status: submitted",
    "you have submitted your assignment",
    "acknowledgement of receipt",
    "your order has been",
    "security alert",
    "password reset",
    "one-time password",
    "verification code",
    "we regret to inform you",
    "thank you for your interest, unfortunately",
    "unsubscribe from this list",
    "view this email in your browser",
    "newsletter",
    "weekly digest",
    "daily digest",
    "top stories for you",
    "quarantined emails",
    "quarantined email",
    "boards inspired by",
    "pinterest",
    "recommended for you",
    "top pins for you",
    "trending on",
    "spam notification",
    "updates: your list of",
]

NOISE_SENDER_DOMAINS = [
    "pinterest.com",
    "explore.pinterest.com",
    "noreply-emailsupport@iitr.ac.in",
    "comms.assemblyai.com",
    "insideapple.apple.com",
]


# ==============================================================================
# Forwarded Email & Event Extraction Helpers
# ==============================================================================

def _parse_email_date_string(s: Optional[str]) -> Optional[datetime]:
    """
    Parses diverse email date header strings into timezone-aware IST datetimes.
    Handles RFC 2822, human-formatted dates (e.g. 'Mon, Oct 19, 2026 at 10:00 AM'),
    and Outlook timestamps ('Tuesday, October 20, 2026 10:15 AM').
    """
    if not s:
        return None
    raw = s.strip()
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt:
            return dt.astimezone(IST)
    except Exception:
        pass

    # Try common forwarded / mail client date formats
    clean = re.sub(r'^(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s*', '', raw, flags=re.IGNORECASE).strip()
    clean = re.sub(r'\bat\b', ' ', clean, flags=re.IGNORECASE)
    clean = re.sub(r'\s+', ' ', clean).strip()

    formats = [
        "%b %d, %Y %I:%M %p",
        "%B %d, %Y %I:%M %p",
        "%d %b %Y %I:%M %p",
        "%d %B %Y %I:%M %p",
        "%b %d, %Y %H:%M",
        "%B %d, %Y %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%b %d, %Y",
        "%B %d, %Y",
        "%d/%m/%Y %H:%M",
        "%d-%m-%Y %H:%M",
    ]
    for fmt in formats:
        try:
            d = datetime.strptime(clean, fmt)
            return d.replace(tzinfo=IST)
        except Exception:
            pass
    return None


def _clean_html_to_text(html_content: str) -> str:
    """Safely converts HTML email bodies to readable plain text with preserved line structure."""
    if not html_content:
        return ""
    text = re.sub(r'<br\s*/?>', '\n', html_content, flags=re.IGNORECASE)
    text = re.sub(r'</?(?:p|div|tr|h\d|li)[^>]*>', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'<[^>]+>', ' ', text)
    text = html.unescape(text)
    lines = [re.sub(r'[ \t]+', ' ', line_item).strip() for line_item in text.splitlines()]
    return '\n'.join(lines).strip()


def _is_ignorable_noise(subject: str, body: str, sender: str = "") -> bool:
    """Returns True if email matches automated receipts, password resets, or newsletter marketing."""
    combined = f"{sender} {subject} {body[:1500]}".lower()
    if any(nt in combined for nt in NOISE_TRIGGERS):
        return True
    sender_lower = (sender or "").lower()
    if any(d in sender_lower for d in NOISE_SENDER_DOMAINS):
        return True
    return False


def normalize_forwarded_message(
    subject: str,
    sender: str,
    body_text: str,
    default_date: Optional[datetime] = None
) -> Tuple[str, str, str, Optional[datetime]]:
    """
    Normalizes forwarded email headers across Gmail desktop/mobile, Outlook, Apple Mail,
    and quoted forwards.
    Returns (cleaned_subject, actual_sender, inner_body, parsed_sent_datetime).
    """
    clean_sub = re.sub(r'^(?:\[?\s*(?:fwd?|fw|re|vs|wg)\s*:\s*\]?\s*)+', '', subject or "", flags=re.IGNORECASE).strip()
    actual_sender = sender or ""
    inner_body = body_text or ""
    parsed_date = default_date

    # 1. Search for forwarded delimiter
    delimiter_patterns = [
        r'-+\s*Forwarded message\s*-+',
        r'-+\s*Original Message\s*-+',
        r'Begin forwarded message:',
        r'-+\s*Forwarded by[^\r\n]*-+',
    ]
    delim_match = None
    for pat in delimiter_patterns:
        m = re.search(pat, inner_body, re.IGNORECASE)
        if m:
            delim_match = m
            break

    if delim_match:
        header_text = inner_body[delim_match.end():delim_match.end() + 1500]
        from_m = re.search(r'(?:From|De|Von):\s*([^\r\n]+)', header_text, re.IGNORECASE)
        date_m = re.search(r'(?:Date|Sent|Date/Time):\s*([^\r\n]+)', header_text, re.IGNORECASE)
        subj_m = re.search(r'(?:Subject|Objet|Betreff):\s*([^\r\n]+)', header_text, re.IGNORECASE)

        if from_m:
            actual_sender = from_m.group(1).strip()
        if subj_m:
            raw_s = subj_m.group(1).strip()
            cs = re.sub(r'^(?:\[?\s*(?:fwd?|fw|re|vs|wg)\s*:\s*\]?\s*)+', '', raw_s, flags=re.IGNORECASE).strip()
            if cs:
                clean_sub = cs
        if date_m:
            dt = _parse_email_date_string(date_m.group(1))
            if dt:
                parsed_date = dt

        last_match_end = max(
            [m.end() for m in [from_m, date_m, subj_m] if m] or [0]
        )
        if last_match_end > 0:
            after_headers = header_text[last_match_end:]
            empty_m = re.match(r'[\r\n]+', after_headers)
            offset = last_match_end + (empty_m.end() if empty_m else 0)
            inner_body = header_text[offset:] + inner_body[delim_match.end() + 1500:]

    return clean_sub, actual_sender, inner_body.strip(), parsed_date


def clean_forwarded_email(subject: str, sender: str, body_text: str) -> Tuple[str, str, str]:
    """Backward-compatible wrapper returning (clean_subject, actual_sender, inner_body)."""
    sub, snd, bdy, _ = normalize_forwarded_message(subject, sender, body_text)
    return sub, snd, bdy


def parse_ics_calendar(ics_text: str) -> List[Dict[str, Any]]:
    """
    Parses RFC 5545 VCALENDAR content into structured event candidates with exact IST timestamps.
    """
    events: List[Dict[str, Any]] = []
    if not ics_text or "BEGIN:VCALENDAR" not in ics_text.upper():
        return events

    # Unfold lines (RFC 5545 folding is CRLF followed by space/tab)
    unfolded = re.sub(r'[\r\n]+[ \t]', '', ics_text)
    vevent_blocks = re.findall(r'BEGIN:VEVENT(.*?)END:VEVENT', unfolded, re.DOTALL | re.IGNORECASE)

    for block in vevent_blocks:
        item: Dict[str, Any] = {}
        for line in block.splitlines():
            line = line.strip()
            if not line or ':' not in line:
                continue
            prop, val = line.split(':', 1)
            prop_name = prop.split(';')[0].upper().strip()

            if prop_name == 'SUMMARY':
                item['summary'] = val.strip().replace(r'\,', ',').replace(r'\;', ';')
            elif prop_name == 'DESCRIPTION':
                item['description'] = val.strip().replace(r'\,', ',').replace(r'\;', ';').replace(r'\n', '\n')
            elif prop_name == 'LOCATION':
                item['location'] = val.strip().replace(r'\,', ',').replace(r'\;', ';')
            elif prop_name == 'DTSTART':
                item['dtstart_raw'] = val.strip()
            elif prop_name == 'DTEND':
                item['dtend_raw'] = val.strip()

        # Parse DTSTART into IST isoformat
        if 'dtstart_raw' in item:
            val = item['dtstart_raw']
            try:
                if val.endswith('Z'):
                    dt = datetime.strptime(val, '%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
                    item['start_dt'] = dt.astimezone(IST).strftime('%Y-%m-%dT%H:%M:%S+05:30')
                elif len(val) == 8:
                    dt = datetime.strptime(val, '%Y%m%d')
                    item['start_dt'] = dt.strftime('%Y-%m-%dT23:59:00+05:30')
                else:
                    clean_v = val.replace('T', '')[:14]
                    dt = datetime.strptime(clean_v, '%Y%m%d%H%M%S')
                    item['start_dt'] = dt.strftime('%Y-%m-%dT%H:%M:%S+05:30')
            except Exception:
                pass

        if item.get('summary') and item.get('start_dt'):
            events.append(item)
    return events


def _extract_event_datetime(
    text: str,
    email_dt: Optional[datetime] = None
) -> Tuple[Optional[str], bool, str]:
    """
    Extracts due date/time and window information from text.
    Returns (iso_formatted_string, is_explicit, time_window_str).
    """
    now = email_dt if email_dt is not None else now_ist()
    time_window_str = ""

    # 1. Detect time window (e.g. 10:00 AM - 12:00 PM, 6 PM to 8 PM)
    tw_match = re.search(
        r'(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\s*(?:-|–|to)\s*(\d{1,2}(?::\d{2})?\s*(?:am|pm))',
        text,
        re.IGNORECASE
    )
    if tw_match:
        time_window_str = tw_match.group(0).strip()

    # 2. Try explicit textual dates: "28 Oct 2026", "28th October at 5:00 PM", "October 28"
    explicit_date_match = re.search(
        r'\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*'
        r'(?:\s*,?\s*(\d{4}))?(?:\s+(?:at|by)\s+(\d{1,2}(?::\d{2})?\s*(?:am|pm)?))?\b',
        text,
        re.IGNORECASE
    )
    if explicit_date_match:
        try:
            day = int(explicit_date_match.group(1))
            mon_str = explicit_date_match.group(2).lower()[:3]
            months = {
                "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
                "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12
            }
            mon = months.get(mon_str, now.month)
            year = int(explicit_date_match.group(3) or now.year)
            time_str = explicit_date_match.group(4) or "23:59"
            hr = 23
            mn = 59
            t_match = re.search(r'\b(\d{1,2}):(\d{2})(?:\s*(am|pm))?\b|\b(\d{1,2})\s*(am|pm)\b', time_str, re.IGNORECASE)
            if t_match:
                if t_match.group(1):
                    hr = int(t_match.group(1))
                    mn = int(t_match.group(2))
                    ampm = (t_match.group(3) or "").lower()
                else:
                    hr = int(t_match.group(4))
                    mn = 0
                    ampm = (t_match.group(5) or "").lower()
                if ampm == "pm" and hr < 12:
                    hr += 12
                elif ampm == "am" and hr == 12:
                    hr = 0
            target_dt = datetime(year, mon, day, hr, mn, 0, tzinfo=IST)
            return target_dt.strftime("%Y-%m-%dT%H:%M:%S+05:30"), True, time_window_str
        except Exception:
            pass

    # 3. Check for DD/MM/YYYY or DD-MM-YYYY
    dmy_match = re.search(r'\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})(?:\s+(?:at|by)?\s*(\d{1,2}(?::\d{2})?\s*(?:am|pm)?))?\b', text, re.IGNORECASE)
    if dmy_match:
        try:
            d = int(dmy_match.group(1))
            m = int(dmy_match.group(2))
            y = int(dmy_match.group(3))
            time_str = dmy_match.group(4) or "23:59"
            hr = 23
            mn = 59
            t_match = re.search(r'\b(\d{1,2}):(\d{2})(?:\s*(am|pm))?\b|\b(\d{1,2})\s*(am|pm)\b', time_str, re.IGNORECASE)
            if t_match:
                if t_match.group(1):
                    hr = int(t_match.group(1))
                    mn = int(t_match.group(2))
                    ampm = (t_match.group(3) or "").lower()
                else:
                    hr = int(t_match.group(4))
                    mn = 0
                    ampm = (t_match.group(5) or "").lower()
                if ampm == "pm" and hr < 12:
                    hr += 12
                elif ampm == "am" and hr == 12:
                    hr = 0
            if 1 <= d <= 31 and 1 <= m <= 12:
                target_dt = datetime(y, m, d, hr, mn, 0, tzinfo=IST)
                return target_dt.strftime("%Y-%m-%dT%H:%M:%S+05:30"), True, time_window_str
        except Exception:
            pass

    # 4. Fallback to NLP date extractor (_parse_due_date_time)
    parsed_nlp, _ = _parse_due_date_time(text, base_dt=now)
    if parsed_nlp:
        try:
            dt = datetime.strptime(parsed_nlp, "%Y-%m-%d %H:%M").replace(tzinfo=IST)
            return dt.strftime("%Y-%m-%dT%H:%M:%S+05:30"), True, time_window_str
        except Exception:
            pass

    return None, False, time_window_str


def _classify_event_intent(
    subject: str,
    body: str,
    course: str,
    has_explicit_date: bool,
    is_ics: bool = False
) -> Tuple[str, str]:
    """
    Classifies event intent into category and confidence:
    Category: 'exam' | 'assignment' | 'career' | 'contest' | 'academic'
    Confidence: 'high' | 'medium' | 'low'
    """
    text = f"{subject} {body}".lower()

    if is_ics:
        category = "career" if any(w in text for w in ("interview", "assessment", "shortlist", "oa")) else "exam"
        return category, "high"

    # Category classification
    if any(k in text for k in ("midterm", "endterm", "exam", "quiz", "viva", "test", "practical", "evaluation", "hall ticket")):
        category = "exam"
    elif any(k in text for k in ("assignment", "homework", "project", "presentation", "submission", "lab report")):
        category = "assignment"
    elif any(k in text for k in ("oa", "interview", "shortlist", "intern", "internship", "placement", "hiring", "recruitment", "drive", "online assessment")):
        category = "career"
    elif any(k in text for k in ("hackathon", "contest", "codeforces", "leetcode", "unstop", "icpc")):
        category = "contest"
    else:
        category = "academic"

    # Confidence scoring
    if has_explicit_date and (course or category in ("career", "contest")):
        confidence = "high"
    elif has_explicit_date or course:
        confidence = "medium"
    else:
        confidence = "low"

    return category, confidence


def parse_email_for_events(
    subject: str,
    sender: str,
    body_text: str,
    courses: Dict[str, Any],
    msg_id: str,
    email_date: Optional[datetime] = None,
    ics_content: Optional[str] = None,
    html_body: Optional[str] = None,
    attachments: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """
    Parses an email to determine if it describes academic or career event(s)/deadline(s).
    Supports .ics calendar invites, multi-event circular splitting, forwarded message
    normalization, rich HTML bodies, attachments, and smart category/confidence classification.
    Returns a list of candidate dictionaries.
    """
    clean_sub, actual_sender, inner_body, parsed_sent_dt = normalize_forwarded_message(
        subject, sender, body_text, default_date=email_date
    )
    anchor_dt = parsed_sent_dt or email_date or now_ist()
    att_list = attachments or []
    safe_html = html_body or ""

    # 1. Parse .ics calendar invite if present
    if ics_content:
        ics_events = parse_ics_calendar(ics_content)
        if ics_events:
            results = []
            for idx, ev in enumerate(ics_events):
                sub_id = msg_id if len(ics_events) == 1 else f"{msg_id}#ics-{idx+1}"
                det_course, _ = _extract_course(f"{ev.get('summary', '')} {ev.get('description', '')}", courses)
                cat, conf = _classify_event_intent(ev.get("summary", ""), ev.get("description", ""), det_course, True, is_ics=True)
                results.append({
                    "id": str(uuid.uuid4().hex[:12]),
                    "msg_id": sub_id,
                    "subject": ev.get("summary") or clean_sub or "Calendar Event",
                    "sender": actual_sender,
                    "snippet": (ev.get("description") or ev.get("location") or inner_body[:250]).strip().replace("\n", " ")[:250],
                    "body": ev.get("description") or inner_body.strip(),
                    "html_body": safe_html,
                    "attachments": att_list,
                    "guessed_date": ev.get("start_dt"),
                    "course": det_course,
                    "category": cat,
                    "confidence": conf,
                    "status": "pending",
                })
            return results

    # 2. Rejection of automated receipts / noise
    if _is_ignorable_noise(clean_sub, inner_body, actual_sender):
        return []

    # 3. Fast keyword trigger check across full body
    full_text = f"{clean_sub} {inner_body}"
    has_event_keyword = any(kw in full_text.lower() for kw in EVENT_KEYWORDS)
    if not has_event_keyword:
        return []

    # 4. Multi-Event Circular Splitting (bulleted / numbered lines with distinct course + dates)
    lines = [line_str.strip() for line_str in inner_body.splitlines() if line_str.strip()]
    multi_candidates: List[Dict[str, Any]] = []
    for l_idx, line in enumerate(lines):
        line_course, rem_text = _extract_course(line, courses)
        line_date, has_explicit_line_date, _ = _extract_event_datetime(rem_text, email_dt=anchor_dt)
        if line_course and line_date and has_explicit_line_date:
            cat, conf = _classify_event_intent(line, inner_body, line_course, True)
            line_title = re.sub(r'^\s*(?:[-*•]|\d+[.)])\s*', '', line).strip()
            # Clean up line title
            line_title = re.sub(r'\s*[:–-]\s*\d{1,2}.*$', '', line_title).strip()
            multi_candidates.append({
                "id": str(uuid.uuid4().hex[:12]),
                "msg_id": f"{msg_id}#event-{len(multi_candidates)+1}",
                "subject": f"{line_course}: {line_title or clean_sub}",
                "sender": actual_sender,
                "snippet": line[:250],
                "body": inner_body.strip(),
                "html_body": safe_html,
                "attachments": att_list,
                "guessed_date": line_date,
                "course": line_course,
                "category": cat,
                "confidence": conf,
                "status": "pending",
            })

    if len(multi_candidates) >= 2:
        return multi_candidates

    # 5. Single-event extraction
    detected_course, _ = _extract_course(full_text, courses)
    guessed_date, has_explicit_date, _ = _extract_event_datetime(full_text, email_dt=anchor_dt)

    if not guessed_date:
        # Check title / snippet with _parse_due_date_time
        guessed_nlp, _ = _parse_due_date_time(clean_sub, base_dt=anchor_dt)
        if guessed_nlp:
            try:
                dt = datetime.strptime(guessed_nlp, "%Y-%m-%d %H:%M").replace(tzinfo=IST)
                guessed_date = dt.strftime("%Y-%m-%dT%H:%M:%S+05:30")
                has_explicit_date = True
            except Exception:
                pass

    category, confidence = _classify_event_intent(clean_sub, inner_body, detected_course, has_explicit_date)

    snippet = inner_body[:250].strip().replace("\n", " ").replace("\r", " ")
    full_body = inner_body.strip() or snippet

    return [{
        "id": str(uuid.uuid4().hex[:12]),
        "msg_id": msg_id,
        "subject": clean_sub or "Academic / Career Event",
        "sender": actual_sender,
        "snippet": snippet,
        "body": full_body,
        "html_body": safe_html,
        "attachments": att_list,
        "guessed_date": guessed_date or "",
        "course": detected_course,
        "category": category,
        "confidence": confidence,
        "status": "pending",
    }]


def parse_email_for_event(
    subject: str,
    sender: str,
    body_text: str,
    courses: Dict[str, Any],
    msg_id: str,
    html_body: Optional[str] = None,
    attachments: Optional[List[Dict[str, Any]]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Backward-compatible 1-to-1 event parser for existing callers and test suites.
    """
    results = parse_email_for_events(subject, sender, body_text, courses, msg_id, html_body=html_body, attachments=attachments)
    return results[0] if results else None


# ==============================================================================
# IMAP Configuration & Direct Gmail SSL Sync
# ==============================================================================

def get_imap_config() -> Optional[Dict[str, Any]]:
    """Retrieves stored IMAP configuration from PostgreSQL system_config or environment, decrypting app_password."""
    cfg = db_get_config("email_imap_config")
    if cfg and isinstance(cfg, dict) and cfg.get("email") and cfg.get("app_password"):
        try:
            decrypted = dict(cfg)
            decrypted["app_password"] = decrypt_secret(str(cfg["app_password"]))
            return decrypted
        except ValueError:
            logger.warning("Stored IMAP configuration could not be decrypted with current key; ignoring stale secret")

    env_user = os.environ.get("OMNIDASH_GMAIL_USER")
    env_pass = os.environ.get("OMNIDASH_GMAIL_APP_PASSWORD")
    if env_user and env_pass:
        return {
            "email": env_user.strip(),
            "app_password": env_pass.strip().replace(" ", ""),
            "server": os.environ.get("OMNIDASH_GMAIL_IMAP_SERVER", "imap.gmail.com"),
            "port": int(os.environ.get("OMNIDASH_GMAIL_IMAP_PORT", 993)),
            "enabled": True,
        }
    return None


def save_imap_config(email_addr: str, app_password: str) -> Tuple[bool, str]:
    """
    Tests an IMAP SSL connection to Gmail and, if valid, saves encrypted credentials
    to PostgreSQL system_config.
    """
    clean_email = (email_addr or "").strip()
    clean_pw = (app_password or "").strip().replace(" ", "")

    if not clean_email or not clean_pw:
        return False, "Email address and App Password are required"

    # Test IMAP connection unless watchers/external network probes are explicitly disabled for E2E
    if os.environ.get("OMNIDASH_DISABLE_WATCHERS", "").lower() not in ("1", "true", "yes"):
        try:
            mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
            mail.login(clean_email, clean_pw)
            mail.select("INBOX", readonly=True)
            mail.logout()
        except Exception as e:
            err_msg = str(e)
            if "AUTHENTICATIONFAILED" in err_msg or "Invalid credentials" in err_msg:
                return False, "Authentication failed. Please verify 2-Step Verification is active and use a 16-character Google App Password (not your normal password)."
            return False, f"IMAP connection test failed: {err_msg}"

    cfg = {
        "email": clean_email,
        "app_password": encrypt_secret(clean_pw),
        "server": "imap.gmail.com",
        "port": 993,
        "enabled": True,
        "updated_at": datetime.now().isoformat(),
    }
    db_set_config("email_imap_config", cfg)
    return True, f"Successfully connected to {clean_email}"


def disconnect_email() -> bool:
    """Disconnects both IMAP and OAuth configurations."""
    db_set_config("email_imap_config", None)
    db_delete_inbox_token()
    return True


def clear_imap_config() -> bool:
    """Clears only stored IMAP configuration while preserving Google OAuth tokens."""
    db_set_config("email_imap_config", None)
    return True


def _record_imap_sync_error(err_msg: str) -> None:
    """Records IMAP authentication/fetch failure onto stored IMAP config without altering its secret."""
    raw_cfg = db_get_config("email_imap_config")
    if isinstance(raw_cfg, dict):
        updated_cfg = dict(raw_cfg)
        pw_val = str(updated_cfg.get("app_password") or "")
        if pw_val and not is_encrypted_secret(pw_val):
            updated_cfg["app_password"] = encrypt_secret(pw_val)
        updated_cfg["last_error"] = err_msg[:400]
        db_set_config("email_imap_config", updated_cfg)
    return True


def _decode_mime_header(header_value: Optional[str]) -> str:
    """Safely decodes RFC 2047 MIME encoded headers."""
    if not header_value:
        return ""
    try:
        decoded_frags = decode_header(header_value)
        parts = []
        for frag, enc in decoded_frags:
            if isinstance(frag, bytes):
                parts.append(frag.decode(enc or "utf-8", errors="replace"))
            else:
                parts.append(str(frag))
        return "".join(parts).strip()
    except Exception:
        return str(header_value).strip()


def sync_gmail_imap(
    email_addr: str,
    app_password: str,
    days_back: int = 7,
    max_results: int = 30
) -> Tuple[bool, Dict[str, Any]]:
    """
    Connects to Gmail via IMAP SSL, searches for recent event emails (including
    forwarded messages), extracts event candidates, and stores them into inbox_items.
    """
    courses = load_courses()
    clean_email = email_addr.strip()
    clean_pw = app_password.strip().replace(" ", "")

    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
        mail.login(clean_email, clean_pw)
        mail.select("INBOX", readonly=True)
    except Exception as e:
        logger.error("IMAP login failed for %s: %s", clean_email, e)
        err_detail = f"IMAP connection failed: {e}"
        _record_imap_sync_error(err_detail)
        return False, {"error": "auth_failed", "message": err_detail}

    try:
        # Search for messages in the last N days
        since_date = (datetime.now() - timedelta(days=days_back)).strftime("%d-%b-%Y")

        # 1. First attempt: Gmail native X-GM-RAW search with comprehensive query
        after_str = (datetime.now() - timedelta(days=days_back)).strftime("%Y/%m/%d")
        x_gm_query = f'after:{after_str} ({GMAIL_SEARCH_QUERY_TERMS})'

        status, data = mail.search(None, f'X-GM-RAW "{x_gm_query}"')
        if status != "OK" or not data or not data[0]:
            # Fallback to standard SINCE search
            status, data = mail.search(None, f'(SINCE "{since_date}")')

        if status != "OK" or not data or not data[0]:
            mail.logout()
            return True, {"synced": 0, "new": 0, "message": "No matching messages found"}

        raw_mids = data[0].split()
        # Sort newest first and limit
        msg_uids = raw_mids[::-1][:max_results]

        new_count = 0
        synced_count = len(msg_uids)

        for mid in msg_uids:
            try:
                res, fetch_data = mail.fetch(mid, "(BODY.PEEK[])")
                if res != "OK" or not fetch_data or not fetch_data[0]:
                    continue

                raw_bytes = fetch_data[0][1]
                if not isinstance(raw_bytes, (bytes, bytearray)):
                    continue
                msg = email.message_from_bytes(raw_bytes)

                subject = _decode_mime_header(msg.get("Subject", "Untitled Event"))
                sender = _decode_mime_header(msg.get("From", ""))
                msg_id = msg.get("Message-ID", "").strip() or f"imap-{mid.decode('ascii', errors='ignore')}"

                # Extract sent date header
                raw_date = msg.get("Date", "")
                msg_date = _parse_email_date_string(raw_date)

                # Extract body text, HTML, and attachments
                body_parts = []
                html_parts = []
                attachments = []
                ics_content = None

                if msg.is_multipart():
                    for part in msg.walk():
                        content_type = (part.get_content_type() or "").lower()
                        content_disp = str(part.get("Content-Disposition", "")).lower()
                        raw_fname = part.get_filename()
                        filename = _decode_mime_header(raw_fname) if raw_fname else ""

                        if content_type in ("text/calendar", "application/ics") or (filename and filename.lower().endswith(".ics")):
                            p_bytes = part.get_payload(decode=True)
                            if isinstance(p_bytes, (bytes, bytearray)):
                                ics_content = p_bytes.decode(part.get_content_charset() or "utf-8", errors="replace")
                                continue

                        # Attachment detection
                        is_attachment = "attachment" in content_disp or (filename and content_type not in ("text/plain", "text/html", "multipart/mixed", "multipart/alternative", "multipart/related"))
                        if is_attachment and filename:
                            p_bytes = part.get_payload(decode=True)
                            if isinstance(p_bytes, (bytes, bytearray)) and len(p_bytes) > 0:
                                clean_fname = secure_filename(filename) or f"attachment_{len(attachments)+1}"
                                safe_msg_dir = secure_filename(msg_id) or f"imap_{mid.decode('ascii', errors='ignore')}"
                                att_dir = os.path.join(_get_inbox_attachments_dir(), safe_msg_dir)
                                os.makedirs(att_dir, exist_ok=True)
                                att_path = os.path.join(att_dir, clean_fname)
                                try:
                                    with open(att_path, "wb") as af:
                                        af.write(p_bytes)
                                    att_size = len(p_bytes)
                                    attachments.append({
                                        "idx": len(attachments),
                                        "filename": clean_fname,
                                        "original_name": filename,
                                        "size": att_size,
                                        "size_str": format_bytes(att_size),
                                        "content_type": content_type or "application/octet-stream",
                                        "file_path": att_path,
                                        "is_pdf": clean_fname.lower().endswith(".pdf"),
                                        "is_image": any(clean_fname.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp", ".gif")),
                                    })
                                except Exception as we:
                                    logger.warning("Failed to write attachment %s: %s", clean_fname, we)
                            continue

                        if content_type == "text/plain":
                            p_bytes = part.get_payload(decode=True)
                            if isinstance(p_bytes, (bytes, bytearray)):
                                body_parts.append(p_bytes.decode(part.get_content_charset() or "utf-8", errors="replace"))
                        elif content_type == "text/html":
                            p_bytes = part.get_payload(decode=True)
                            if isinstance(p_bytes, (bytes, bytearray)):
                                raw_html = p_bytes.decode(part.get_content_charset() or "utf-8", errors="replace")
                                html_parts.append(raw_html)
                                body_parts.append(_clean_html_to_text(raw_html))
                else:
                    content_type = (msg.get_content_type() or "").lower()
                    p_bytes = msg.get_payload(decode=True)
                    if isinstance(p_bytes, (bytes, bytearray)):
                        raw_str = p_bytes.decode(msg.get_content_charset() or "utf-8", errors="replace")
                        if content_type == "text/html":
                            html_parts.append(raw_str)
                            body_parts.append(_clean_html_to_text(raw_str))
                        elif content_type in ("text/calendar", "application/ics"):
                            ics_content = raw_str
                        else:
                            body_parts.append(raw_str)

                body_text = "\n\n".join(b.strip() for b in body_parts if b.strip())
                raw_full_html = "\n".join(h.strip() for h in html_parts if h.strip())
                sanitized_html = sanitize_email_html(raw_full_html) if raw_full_html else ""
                if not sanitized_html and body_text:
                    sanitized_html = linkify_plain_text(body_text)

                candidates = parse_email_for_events(
                    subject, sender, body_text, courses, msg_id, email_date=msg_date, ics_content=ics_content,
                    html_body=sanitized_html, attachments=attachments
                )
                for candidate in candidates:
                    if db_save_inbox_item(candidate):
                        new_count += 1
            except Exception as item_err:
                logger.debug("Error processing IMAP message %s: %s", mid, item_err)
                continue

        mail.logout()

        # Update last synced timestamp without stripping Fernet encryption on app_password
        raw_cfg = db_get_config("email_imap_config")
        if isinstance(raw_cfg, dict):
            updated_cfg = dict(raw_cfg)
            pw_val = str(updated_cfg.get("app_password") or "")
            if pw_val and not is_encrypted_secret(pw_val):
                updated_cfg["app_password"] = encrypt_secret(pw_val)
            updated_cfg["last_synced"] = datetime.now().isoformat()
            updated_cfg["last_error"] = None
            db_set_config("email_imap_config", updated_cfg)

        return True, {
            "synced": synced_count,
            "new": new_count,
            "message": f"Synced {synced_count} emails from {clean_email} ({new_count} new candidates)",
            "email": clean_email,
            "mode": "imap"
        }
    except Exception as e:
        logger.error("IMAP search/fetch error: %s", e)
        try:
            mail.logout()
        except Exception:
            pass
        _record_imap_sync_error(str(e))
        return False, {"error": "sync_failed", "message": str(e)}


# ==============================================================================
# Google Cloud OAuth 2.0 Credentials & REST API Sync
# ==============================================================================

def _get_credentials_path() -> Optional[str]:
    """Resolves path to client_secret.json / credentials.json."""
    custom_path = os.environ.get("OMNIDASH_GMAIL_CREDENTIALS")
    if custom_path and os.path.exists(custom_path):
        return os.path.abspath(custom_path)

    candidates = [
        os.path.join(settings.RUNTIME_DIR, "gmail_credentials.json"),
        os.path.join(settings.DATA_DIR, "gmail_credentials.json"),
        os.path.join(settings.PROJECT_ROOT, "credentials.json"),
        os.path.join(settings.PROJECT_ROOT, "client_secret.json"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def get_oauth_config() -> Optional[Dict[str, Any]]:
    """Loads client_id and client_secret from configured credentials file or env."""
    client_id = os.environ.get("OMNIDASH_GMAIL_CLIENT_ID")
    client_secret = os.environ.get("OMNIDASH_GMAIL_CLIENT_SECRET")
    if client_id and client_secret:
        return {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": GOOGLE_AUTH_URI,
            "token_uri": GOOGLE_TOKEN_URI,
        }

    path = _get_credentials_path()
    if not path:
        return None

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            info = data.get("installed") or data.get("web") or data
            return {
                "client_id": info.get("client_id"),
                "client_secret": info.get("client_secret"),
                "auth_uri": info.get("auth_uri", GOOGLE_AUTH_URI),
                "token_uri": info.get("token_uri", GOOGLE_TOKEN_URI),
            }
    except Exception as e:
        logger.warning("Could not read OAuth credentials file %s: %s", path, e)
        return None


def is_inbox_configured() -> bool:
    """Returns True if any email connection (IMAP App Password or OAuth) is configured."""
    return get_imap_config() is not None or get_oauth_config() is not None


def is_inbox_connected() -> bool:
    """Returns True if email credentials (IMAP or valid OAuth token) are ready."""
    if get_imap_config() is not None:
        return True
    token = db_get_inbox_token()
    return bool(token and token.get("access_token"))


def get_email_service_status() -> Dict[str, Any]:
    """Returns a unified connectivity report for the frontend and diagnostic APIs."""
    imap_cfg = get_imap_config()
    token = db_get_inbox_token()
    oauth_connected = bool(token and token.get("access_token"))
    imap_has_creds = bool(imap_cfg and imap_cfg.get("email") and imap_cfg.get("app_password"))
    imap_last_error = imap_cfg.get("last_error") if imap_cfg else None
    imap_connected = bool(imap_has_creds and not imap_last_error)

    mode = "none"
    active_email = "garvmehta441@gmail.com"
    last_sync = None

    if oauth_connected and (not imap_connected):
        mode = "oauth"
        oauth_cfg = get_oauth_config()
        if oauth_cfg:
            active_email = oauth_cfg.get("email_address", active_email)
            last_sync = oauth_cfg.get("last_synced")
    elif imap_has_creds and imap_cfg:
        mode = "imap"
        active_email = imap_cfg.get("email", active_email)
        last_sync = imap_cfg.get("last_synced")

    return {
        "status": "ok",
        "email_address": active_email,
        "mode": mode,
        "connected": imap_connected or oauth_connected,
        "configured": is_inbox_configured(),
        "imap_connected": imap_connected,
        "oauth_connected": oauth_connected,
        "last_synced": last_sync,
        "last_error": None if oauth_connected else imap_last_error,
    }


def get_oauth_authorization_url(redirect_uri: str) -> Optional[str]:
    """Generates the Google OAuth consent screen URL requesting strictly read-only access."""
    cfg = get_oauth_config()
    if not cfg or not cfg.get("client_id"):
        return None

    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GMAIL_READONLY_SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
    }
    return f"{cfg.get('auth_uri', GOOGLE_AUTH_URI)}?{urllib.parse.urlencode(params)}"


def exchange_code_for_tokens(code: str, redirect_uri: str) -> Tuple[bool, str]:
    """Exchanges authorization code for access and refresh tokens, saving to SQLite."""
    cfg = get_oauth_config()
    if not cfg:
        return False, "OAuth client credentials not configured"

    payload = {
        "code": code,
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }

    try:
        res = requests.post(cfg.get("token_uri", GOOGLE_TOKEN_URI), data=payload, timeout=10)
        data = res.json()
        if res.status_code != 200:
            err = data.get("error_description") or data.get("error", "Failed to exchange code")
            return False, err

        token_data = {
            "access_token": data["access_token"],
            "refresh_token": data.get("refresh_token", ""),
            "token_expiry": (datetime.now() + timedelta(seconds=data.get("expires_in", 3600))).isoformat(),
            "scopes": data.get("scope", GMAIL_READONLY_SCOPE),
        }
        db_save_inbox_token(token_data)
        return True, "Gmail connected successfully"
    except Exception as e:
        logger.error("Token exchange failed: %s", e)
        return False, str(e)


def get_valid_access_token() -> Optional[str]:
    """Retrieves access token, refreshing it automatically if expired."""
    token = db_get_inbox_token()
    if not token or not token.get("access_token"):
        return None

    expiry_str = token.get("token_expiry")
    if expiry_str:
        try:
            expiry_dt = datetime.fromisoformat(expiry_str)
            if datetime.now() > expiry_dt - timedelta(minutes=2):
                return _refresh_access_token(token.get("refresh_token"))
        except Exception:
            pass

    return token.get("access_token")


def _refresh_access_token(refresh_token: Optional[str]) -> Optional[str]:
    """Refreshes the OAuth access token using the stored refresh_token."""
    if not refresh_token:
        return None

    cfg = get_oauth_config()
    if not cfg:
        return None

    payload = {
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }

    try:
        res = requests.post(cfg.get("token_uri", GOOGLE_TOKEN_URI), data=payload, timeout=10)
        data = res.json()
        if res.status_code == 200 and "access_token" in data:
            new_token = {
                "access_token": data["access_token"],
                "refresh_token": refresh_token,
                "token_expiry": (datetime.now() + timedelta(seconds=data.get("expires_in", 3600))).isoformat(),
                "scopes": data.get("scope", GMAIL_READONLY_SCOPE),
            }
            db_save_inbox_token(new_token)
            return data["access_token"]
    except Exception as e:
        logger.error("Token refresh exception: %s", e)

    return None


def sync_gmail_inbox(days_back: int = 7, max_results: int = 25) -> Tuple[bool, Dict[str, Any]]:
    """
    Fetches matching event messages using the Google REST API.
    Handles forwarded email headers, .ics attachments, and updates inbox_items.
    """
    access_token = get_valid_access_token()
    if not access_token:
        return False, {"error": "not_authenticated", "message": "Gmail account not connected via OAuth"}

    after_date = (datetime.now() - timedelta(days=days_back)).strftime("%Y/%m/%d")
    q = f'after:{after_date} ({GMAIL_SEARCH_QUERY_TERMS})'

    headers = {"Authorization": f"Bearer {access_token}"}
    params = {"q": q, "maxResults": str(max_results)}

    try:
        res = requests.get(GMAIL_MESSAGES_API, headers=headers, params=params, timeout=10)
        if res.status_code != 200:
            return False, {"error": "api_error", "message": f"Gmail API error {res.status_code}: {res.text}"}

        data = res.json()
        messages = data.get("messages", [])
        if not messages:
            return True, {"synced": 0, "new": 0, "message": "No matching messages found"}

        raw_ids = [m["id"] for m in messages if m.get("id")]
        existing_ids = db_get_existing_inbox_msg_ids(raw_ids)

        courses = load_courses()
        new_count = 0

        for msg_id in raw_ids:
            if msg_id in existing_ids:
                continue

            msg_url = f"{GMAIL_MESSAGES_API}/{msg_id}?format=full"
            m_res = requests.get(msg_url, headers=headers, timeout=10)
            if m_res.status_code != 200:
                continue

            m_data = m_res.json()
            payload = m_data.get("payload", {})
            headers_list = payload.get("headers", [])
            header_map = {h.get("name", "").lower(): h.get("value", "") for h in headers_list}

            subject = header_map.get("subject", "Academic / Career Event")
            sender = header_map.get("from", "")
            date_raw = header_map.get("date", "")
            msg_date = _parse_email_date_string(date_raw)

            # Extract body text, HTML, and any attachments
            body_parts = []
            html_parts = []
            attachments = []
            ics_content = None

            def _walk_payload_parts(p: Dict[str, Any]):
                nonlocal ics_content
                mtype = (p.get("mimeType") or "").lower()
                fname = (p.get("filename") or "").strip()
                bdata = p.get("body", {}).get("data")
                decoded = ""
                raw_bytes = None
                if bdata:
                    try:
                        raw_bytes = base64.urlsafe_b64decode(bdata.encode("utf-8"))
                        decoded = raw_bytes.decode("utf-8", errors="replace")
                    except Exception:
                        pass

                if mtype in ("text/calendar", "application/ics") or fname.lower().endswith(".ics"):
                    if decoded:
                        ics_content = decoded
                    return

                # Check if this part is an attachment
                att_id = p.get("body", {}).get("attachmentId")
                if fname and (att_id or raw_bytes):
                    clean_fname = secure_filename(fname) or f"attachment_{len(attachments)+1}"
                    safe_msg_dir = secure_filename(msg_id) or "gmail_att"
                    att_dir = os.path.join(_get_inbox_attachments_dir(), safe_msg_dir)
                    os.makedirs(att_dir, exist_ok=True)
                    att_path = os.path.join(att_dir, clean_fname)

                    if raw_bytes:
                        try:
                            with open(att_path, "wb") as af:
                                af.write(raw_bytes)
                            att_size = len(raw_bytes)
                            attachments.append({
                                "idx": len(attachments),
                                "filename": clean_fname,
                                "original_name": fname,
                                "size": att_size,
                                "size_str": format_bytes(att_size),
                                "content_type": mtype or "application/octet-stream",
                                "file_path": att_path,
                                "is_pdf": clean_fname.lower().endswith(".pdf"),
                                "is_image": any(clean_fname.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp", ".gif")),
                            })
                        except Exception as we:
                            logger.warning("Failed to save attachment %s: %s", clean_fname, we)
                    elif att_id:
                        try:
                            att_url = f"{GMAIL_MESSAGES_API}/{msg_id}/attachments/{att_id}"
                            a_res = requests.get(att_url, headers=headers, timeout=10)
                            if a_res.status_code == 200:
                                a_data = a_res.json().get("data", "")
                                a_bytes = base64.urlsafe_b64decode(a_data.encode("utf-8"))
                                with open(att_path, "wb") as af:
                                    af.write(a_bytes)
                                att_size = len(a_bytes)
                                attachments.append({
                                    "idx": len(attachments),
                                    "filename": clean_fname,
                                    "original_name": fname,
                                    "size": att_size,
                                    "size_str": format_bytes(att_size),
                                    "content_type": mtype or "application/octet-stream",
                                    "file_path": att_path,
                                    "is_pdf": clean_fname.lower().endswith(".pdf"),
                                    "is_image": any(clean_fname.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp", ".gif")),
                                })
                        except Exception as ae:
                            logger.warning("Failed to fetch Gmail attachment %s: %s", clean_fname, ae)
                    return

                if mtype == "text/plain" and decoded:
                    body_parts.append(decoded)
                elif mtype == "text/html" and decoded:
                    html_parts.append(decoded)
                    body_parts.append(_clean_html_to_text(decoded))

                for sub in p.get("parts", []):
                    _walk_payload_parts(sub)

            _walk_payload_parts(payload)
            body_text = "\n\n".join(b.strip() for b in body_parts if b.strip())
            if not body_text:
                body_text = m_data.get("snippet", "")
            raw_full_html = "\n".join(h.strip() for h in html_parts if h.strip())
            sanitized_html = sanitize_email_html(raw_full_html) if raw_full_html else ""
            if not sanitized_html and body_text:
                sanitized_html = linkify_plain_text(body_text)

            candidates = parse_email_for_events(
                subject, sender, body_text, courses, msg_id, email_date=msg_date, ics_content=ics_content,
                html_body=sanitized_html, attachments=attachments
            )
            for candidate in candidates:
                if db_save_inbox_item(candidate):
                    new_count += 1

        return True, {
            "synced": len(messages),
            "new": new_count,
            "message": f"Synced {len(messages)} messages ({new_count} new)",
            "mode": "oauth"
        }
    except Exception as e:
        logger.error("Gmail OAuth sync failed: %s", e)
        return False, {"error": "sync_failed", "message": str(e)}
        logger.error("Gmail OAuth sync failed: %s", e)
        return False, {"error": "sync_failed", "message": str(e)}


# ==============================================================================
# Unified Email Sync Dispatcher
# ==============================================================================

def sync_email_inbox(days_back: int = 7, max_results: int = 30) -> Tuple[bool, Dict[str, Any]]:
    """
    Unified entry point for inbox syncing:
    1. Uses IMAP SSL when valid IMAP credentials are present without a recorded failure.
    2. Automatically uses / falls back to Google OAuth 2.0 Gmail API if connected.
    3. Returns actionable error if not configured or if IMAP fails without OAuth fallback.
    """
    imap_cfg = get_imap_config()
    token = db_get_inbox_token()
    oauth_ready = bool(token and token.get("access_token"))

    if imap_cfg and imap_cfg.get("email") and imap_cfg.get("app_password"):
        if not (oauth_ready and imap_cfg.get("last_error")):
            ok, res = sync_gmail_imap(
                email_addr=imap_cfg["email"],
                app_password=imap_cfg["app_password"],
                days_back=days_back,
                max_results=max_results,
            )
            if ok or not oauth_ready:
                return ok, res

    if oauth_ready:
        return sync_gmail_inbox(days_back=days_back, max_results=max_results)

    return False, {
        "error": "not_configured",
        "message": "Email connector not configured. Connect garvmehta441@gmail.com with an App Password or Google Cloud OAuth."
    }


# ==============================================================================
# Inbox Candidate Lifecycle Actions
# ==============================================================================

def save_inbox_candidate_to_deadlines_and_calendar(
    item_id: str,
    title: Optional[str] = None,
    course: Optional[str] = None,
    due_date: Optional[str] = None,
    add_to_calendar: bool = True,
) -> Tuple[bool, str, Dict[str, Any]]:
    """Converts an inbox candidate into both an academic deadline and a timetable event, marking it 'saved'."""
    item = db_get_inbox_item(item_id)
    if not item:
        return False, "Item not found", {}

    deadlines = load_deadlines(max_completed_age_days=None)
    dl_id = f"dl-{uuid.uuid4().hex[:12]}"

    final_title = (title if title and title.strip() else item.get("subject", "Email Event")).strip()
    final_course = (course if course and course.strip() else item.get("course", "")).strip() or "EMAIL"
    final_due = (due_date if due_date and due_date.strip() else item.get("guessed_date") or (now_ist() + timedelta(days=3)).strftime("%Y-%m-%dT23:59:00+05:30")).strip()

    new_deadline = {
        "id": dl_id,
        "title": final_title,
        "course": final_course,
        "due_date": final_due,
        "completed": False,
        "completed_at": None,
    }

    deadlines.append(new_deadline)
    save_deadlines(deadlines)

    calendar_event = None
    if add_to_calendar:
        from v2.backend.services.schedule_sync import upsert_timetable_event_from_due

        raw_cat = (item.get("category") or "").strip().lower()
        cal_cat = raw_cat if raw_cat in ("exam", "contest", "deadline") else "deadline"
        sender = (item.get("sender") or "").strip()
        notes = f"Added from Inbox ({sender})" if sender else "Added from Inbox"
        calendar_event = upsert_timetable_event_from_due(
            event_id=f"tt-inbox-{item_id}",
            title=final_title,
            due_raw=final_due,
            course_code=final_course,
            category=cal_cat,
            notes=notes,
        )

    db_update_inbox_item_status(item_id, "saved")

    msg = (
        f"Added to tasks & calendar: {new_deadline['title']}"
        if calendar_event
        else f"Saved to tasks: {new_deadline['title']}"
    )
    return True, msg, {"deadline": new_deadline, "calendar_event": calendar_event}


def save_inbox_candidate_to_deadlines(
    item_id: str,
    title: Optional[str] = None,
    course: Optional[str] = None,
    due_date: Optional[str] = None,
    add_to_calendar: bool = True,
) -> Tuple[bool, str]:
    """Converts an inbox candidate into an academic deadline + calendar event and marks it 'saved'."""
    ok, msg, _ = save_inbox_candidate_to_deadlines_and_calendar(
        item_id,
        title=title,
        course=course,
        due_date=due_date,
        add_to_calendar=add_to_calendar,
    )
    return ok, msg


def dismiss_inbox_candidate(item_id: str) -> Tuple[bool, str]:
    """Marks an inbox candidate as dismissed."""
    item = db_get_inbox_item(item_id)
    if not item:
        return False, "Item not found"

    db_update_inbox_item_status(item_id, "dismissed")
    return True, "Item dismissed"


def fetch_email_details_on_demand(item_id: str) -> Optional[Dict[str, Any]]:
    """
    On-demand email enricher: if an inbox candidate in SQLite lacks attachments or rich html_body,
    connects via IMAP to fetch complete MIME parts, caches attachments to disk,
    updates SQLite, and returns the enriched item.
    """
    item = db_get_inbox_item(item_id)
    if not item:
        return None

    # If it already has both attachments and html_body populated, return directly
    has_html = bool(item.get("html_body"))
    has_att = bool(item.get("attachments") and len(item.get("attachments")) > 0)
    if has_html and has_att:
        return item

    imap_cfg = get_imap_config()
    if not imap_cfg or not imap_cfg.get("email") or not imap_cfg.get("app_password"):
        return item

    msg_id = item.get("msg_id", "")
    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
        mail.login(imap_cfg["email"].strip(), imap_cfg["app_password"].strip().replace(" ", ""))
        mail.select("INBOX", readonly=True)

        clean_mid = msg_id.split("#")[0].replace('"', "").replace("\r", "").replace("\n", "").strip()
        status, data = mail.search(None, f'(HEADER Message-ID "{clean_mid}")')
        if status != "OK" or not data or not data[0]:
            clean_sub = item.get("subject", "").replace('"', '').strip()
            if clean_sub:
                status, data = mail.search(None, f'(SUBJECT "{clean_sub}")')

        if status == "OK" and data and data[0]:
            target_uid = data[0].split()[-1]
            res, fetch_data = mail.fetch(target_uid, "(BODY.PEEK[])")
            if res == "OK" and fetch_data and fetch_data[0]:
                raw_bytes = fetch_data[0][1]
                if isinstance(raw_bytes, (bytes, bytearray)):
                    msg = email.message_from_bytes(raw_bytes)
                    html_parts = []
                    text_parts = []
                    attachments = []

                    if msg.is_multipart():
                        for part in msg.walk():
                            content_type = (part.get_content_type() or "").lower()
                            content_disp = str(part.get("Content-Disposition", "")).lower()
                            raw_fname = part.get_filename()
                            filename = _decode_mime_header(raw_fname) if raw_fname else ""

                            if content_type in ("text/calendar", "application/ics") or (filename and filename.lower().endswith(".ics")):
                                continue

                            is_attachment = "attachment" in content_disp or (filename and content_type not in ("text/plain", "text/html", "multipart/mixed", "multipart/alternative", "multipart/related"))
                            if is_attachment and filename:
                                p_bytes = part.get_payload(decode=True)
                                if isinstance(p_bytes, (bytes, bytearray)) and len(p_bytes) > 0:
                                    clean_fname = secure_filename(filename) or f"attachment_{len(attachments)+1}"
                                    att_dir = os.path.join(_get_inbox_attachments_dir(), item_id)
                                    os.makedirs(att_dir, exist_ok=True)
                                    att_path = os.path.join(att_dir, clean_fname)
                                    with open(att_path, "wb") as af:
                                        af.write(p_bytes)
                                    att_size = len(p_bytes)
                                    attachments.append({
                                        "idx": len(attachments),
                                        "filename": clean_fname,
                                        "original_name": filename,
                                        "size": att_size,
                                        "size_str": format_bytes(att_size),
                                        "content_type": content_type or "application/octet-stream",
                                        "file_path": att_path,
                                        "is_pdf": clean_fname.lower().endswith(".pdf"),
                                        "is_image": any(clean_fname.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp", ".gif")),
                                    })
                                continue

                            if content_type == "text/plain":
                                p_bytes = part.get_payload(decode=True)
                                if isinstance(p_bytes, (bytes, bytearray)):
                                    text_parts.append(p_bytes.decode(part.get_content_charset() or "utf-8", errors="replace"))
                            elif content_type == "text/html":
                                p_bytes = part.get_payload(decode=True)
                                if isinstance(p_bytes, (bytes, bytearray)):
                                    html_parts.append(p_bytes.decode(part.get_content_charset() or "utf-8", errors="replace"))

                    raw_html = "\n".join(h.strip() for h in html_parts if h.strip())
                    sanitized_html = sanitize_email_html(raw_html) if raw_html else ""
                    if not sanitized_html and text_parts:
                        sanitized_html = linkify_plain_text("\n\n".join(text_parts))

                    item["html_body"] = sanitized_html
                    item["attachments"] = attachments
                    db_save_inbox_item(item)

        mail.logout()
    except Exception as e:
        logger.warning("On-demand email enricher failed for %s: %s", item_id, e)

    return db_get_inbox_item(item_id) or item


def save_attachment_to_vault(item_id: str, attachment_idx: int, custom_dest_dir: Optional[str] = None) -> Tuple[bool, str, Dict[str, Any]]:
    """
    Saves an email attachment directly to the active external HDD vault.
    Intelligently routes to the corresponding course directory (e.g. 'Class Work/2.1/MAB-103 Numerical Methods').
    """
    item = db_get_inbox_item(item_id)
    if not item:
        return False, "Inbox candidate not found", {}

    attachments = item.get("attachments") or []
    if attachment_idx < 0 or attachment_idx >= len(attachments):
        return False, "Invalid attachment index", {}

    att = attachments[attachment_idx]
    file_path = att.get("file_path")
    if not file_path or not os.path.exists(file_path):
        return False, "Attachment file not found on server", {}

    if not is_vault_mounted():
        return False, "Vault drive is offline or not mounted", {}

    vault_root = get_vault_dir()

    # Determine destination folder
    dest_dir = None
    if custom_dest_dir:
        dest_dir = get_safe_vault_path(custom_dest_dir)

    if not dest_dir:
        course_code = (item.get("course") or "").upper()
        classwork_dir = os.path.join(vault_root, "Class Work")
        if os.path.exists(classwork_dir) and course_code:
            for root, dirs, _ in os.walk(classwork_dir):
                for d in dirs:
                    if course_code in d.upper():
                        dest_dir = os.path.join(root, d)
                        break
                if dest_dir:
                    break

    if not dest_dir:
        dest_dir = os.path.join(vault_root, "Class Work", item.get("course") or "Inbox")

    os.makedirs(dest_dir, exist_ok=True)
    raw_name = att.get("filename") or os.path.basename(file_path)
    clean_name = secure_filename(raw_name)
    if not clean_name:
        clean_name = f"attachment_{int(datetime.now().timestamp())}.dat"

    # Validate extension against ALLOWED_VAULT_EXTENSIONS
    ext = clean_name.rsplit(".", 1)[-1].lower() if "." in clean_name else ""
    if ext not in ALLOWED_VAULT_EXTENSIONS:
        return False, f"Attachment file type .{ext} not permitted in vault", {}

    final_dest = os.path.join(dest_dir, clean_name)
    real_final_dest = os.path.realpath(final_dest)
    real_vault_root = os.path.realpath(vault_root)
    if not (real_final_dest == real_vault_root or real_final_dest.startswith(real_vault_root + os.sep)):
        return False, "Destination path escapes vault boundaries", {}

    if os.path.exists(final_dest):
        base, extension = os.path.splitext(clean_name)
        counter = 1
        while os.path.exists(final_dest):
            final_dest = os.path.join(dest_dir, f"{base} ({counter}){extension}")
            counter += 1
        clean_name = os.path.basename(final_dest)
        real_final_dest = os.path.realpath(final_dest)
        if not (real_final_dest == real_vault_root or real_final_dest.startswith(real_vault_root + os.sep)):
            return False, "Destination path escapes vault boundaries", {}

    shutil.copy2(file_path, final_dest)
    invalidate_vault_cache()

    rel_vault_path = os.path.relpath(final_dest, vault_root).replace(os.sep, "/")
    return True, f"Saved '{clean_name}' to Vault", {
        "filename": clean_name,
        "vault_path": rel_vault_path,
        "dest_dir": os.path.relpath(dest_dir, vault_root).replace(os.sep, "/")
    }
