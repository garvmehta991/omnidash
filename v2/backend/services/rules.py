"""
Configurable Parser Aliases & Email Triage Rules Service for OmniDash v2.

Moves hardcoded `COURSE_ALIASES` (from `capture.py`) and hardcoded email
triage keywords/noise filters/category rules (from `inbox.py`) into PostgreSQL
`system_config` so users can inspect, customize, or reset them from the UI.
"""

from __future__ import annotations

from copy import deepcopy
import re
from typing import Any, Dict, List

from v2.backend.services.db import db_get_config, db_set_config

_ALIASES_KEY = "course_aliases"
_TRIAGE_RULES_KEY = "email_triage_rules"

DEFAULT_COURSE_ALIASES: Dict[str, str] = {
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

DEFAULT_EMAIL_TRIAGE_RULES: Dict[str, Any] = {
    "event_keywords": [
        "deadline", "exam", "examination", "submission", "test", "quiz", "assignment",
        "project", "presentation", "midterm", "endterm", "viva", "lab", "practical",
        "evaluation", "hall ticket", "admit card", "commencement", "rescheduled", "postponed",
        "due date", "timetable", "schedule", "syllabus",
        "intern", "internship", "interview", "oa", "shortlist", "assessment",
        "hiring", "recruitment", "drive", "challenge", "online assessment",
        "test link", "oa link", "google meet", "zoom", "teams", "venue", "slot",
        "hackathon", "contest", "codeforces", "leetcode", "unstop", "icpc",
        "registration", "moodle", "classroom",
    ],
    "noise_triggers": [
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
    ],
    "noise_sender_domains": [
        "pinterest.com",
        "explore.pinterest.com",
        "noreply-emailsupport@iitr.ac.in",
        "comms.assemblyai.com",
        "insideapple.apple.com",
    ],
    "category_rules": {
        "exam": ["midterm", "endterm", "exam", "quiz", "viva", "test", "practical", "evaluation", "hall ticket"],
        "assignment": ["assignment", "homework", "project", "presentation", "submission", "lab report"],
        "career": ["oa", "interview", "shortlist", "intern", "internship", "placement", "hiring", "recruitment", "drive", "online assessment"],
        "contest": ["hackathon", "contest", "codeforces", "leetcode", "unstop", "icpc"],
    },
}


def _clean_phrase_list(raw: Any, fallback: List[str]) -> List[str]:
    if not isinstance(raw, list):
        return list(fallback)
    seen: set[str] = set()
    out: List[str] = []
    for item in raw:
        val = str(item or "").strip().lower()
        if val and val not in seen:
            seen.add(val)
            out.append(val)
    return out


def get_course_aliases() -> Dict[str, str]:
    """Loads DB-backed quick-capture & email parser course aliases (seeding defaults on first read)."""
    stored = db_get_config(_ALIASES_KEY, default=None)
    if isinstance(stored, dict):
        cleaned: Dict[str, str] = {}
        for k, v in stored.items():
            alias = str(k or "").strip().lower()
            code = str(v or "").strip().upper()
            if alias and code:
                cleaned[alias] = code
        return cleaned

    seed = dict(DEFAULT_COURSE_ALIASES)
    db_set_config(_ALIASES_KEY, seed)
    return seed


def save_course_aliases(aliases: Dict[str, str]) -> Dict[str, str]:
    """Validates and persists custom course alias mappings in DB."""
    if not isinstance(aliases, dict):
        raise ValueError("aliases must be an object mapping alias -> course code")
    cleaned: Dict[str, str] = {}
    for k, v in aliases.items():
        alias = str(k or "").strip().lower()[:100]
        code = str(v or "").strip().upper()[:32]
        if alias and code:
            cleaned[alias] = code
    db_set_config(_ALIASES_KEY, cleaned)
    return cleaned


def get_email_triage_rules() -> Dict[str, Any]:
    """Loads DB-backed email triage keywords, noise filters, and category rules."""
    stored = db_get_config(_TRIAGE_RULES_KEY, default=None)
    if isinstance(stored, dict):
        cat_raw = stored.get("category_rules") if isinstance(stored.get("category_rules"), dict) else {}
        cat_rules: Dict[str, List[str]] = {}
        for cat in ("exam", "assignment", "career", "contest"):
            cat_rules[cat] = _clean_phrase_list(
                cat_raw.get(cat),
                DEFAULT_EMAIL_TRIAGE_RULES["category_rules"][cat],
            )
        return {
            "event_keywords": _clean_phrase_list(
                stored.get("event_keywords"), DEFAULT_EMAIL_TRIAGE_RULES["event_keywords"]
            ),
            "noise_triggers": _clean_phrase_list(
                stored.get("noise_triggers"), DEFAULT_EMAIL_TRIAGE_RULES["noise_triggers"]
            ),
            "noise_sender_domains": _clean_phrase_list(
                stored.get("noise_sender_domains"),
                DEFAULT_EMAIL_TRIAGE_RULES["noise_sender_domains"],
            ),
            "category_rules": cat_rules,
        }

    seed = deepcopy(DEFAULT_EMAIL_TRIAGE_RULES)
    db_set_config(_TRIAGE_RULES_KEY, seed)
    return seed


def save_email_triage_rules(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Validates and saves DB-backed email triage rules."""
    current = get_email_triage_rules()
    cat_in = payload.get("category_rules") if isinstance(payload.get("category_rules"), dict) else {}
    cat_out: Dict[str, List[str]] = {}
    for cat in ("exam", "assignment", "career", "contest"):
        cat_out[cat] = _clean_phrase_list(
            cat_in.get(cat) if cat in cat_in else current["category_rules"][cat],
            DEFAULT_EMAIL_TRIAGE_RULES["category_rules"][cat],
        )

    cleaned = {
        "event_keywords": _clean_phrase_list(
            payload.get("event_keywords") if "event_keywords" in payload else current["event_keywords"],
            DEFAULT_EMAIL_TRIAGE_RULES["event_keywords"],
        ),
        "noise_triggers": _clean_phrase_list(
            payload.get("noise_triggers") if "noise_triggers" in payload else current["noise_triggers"],
            DEFAULT_EMAIL_TRIAGE_RULES["noise_triggers"],
        ),
        "noise_sender_domains": _clean_phrase_list(
            payload.get("noise_sender_domains")
            if "noise_sender_domains" in payload
            else current["noise_sender_domains"],
            DEFAULT_EMAIL_TRIAGE_RULES["noise_sender_domains"],
        ),
        "category_rules": cat_out,
    }
    db_set_config(_TRIAGE_RULES_KEY, cleaned)
    return cleaned


def reset_rules_to_defaults(target: str = "all") -> Dict[str, Any]:
    """Resets course_aliases, email_triage_rules, or both to defaults."""
    t = (target or "all").strip().lower()
    if t in ("aliases", "course_aliases", "all"):
        db_set_config(_ALIASES_KEY, dict(DEFAULT_COURSE_ALIASES))
    if t in ("triage", "email_triage_rules", "all"):
        db_set_config(_TRIAGE_RULES_KEY, deepcopy(DEFAULT_EMAIL_TRIAGE_RULES))
    return {
        "course_aliases": get_course_aliases(),
        "email_triage_rules": get_email_triage_rules(),
    }


def build_gmail_search_query(rules: Dict[str, Any]) -> str:
    """Constructs a safe Gmail search query string from the configured event_keywords."""
    terms = [re.sub(r'["()]', "", kw).strip() for kw in (rules.get("event_keywords") or [])]
    safe_terms = [f'"{t}"' if " " in t else t for t in terms if t][:32]
    if not safe_terms:
        return "deadline OR exam OR assignment OR contest"
    return " OR ".join(safe_terms)
