"""
Configurable Milestones, Focus Modes & Daily Habits Service for OmniDash v2.

Replaces single hardcoded `intern_target_date` and 4 fixed rituals (`math`, `prob`,
`cp`, `course`) with DB-persisted custom Milestones and switchable Daily Habit
Modes (`Semester Mode`, `Contest Prep Mode`, `Builder / Project Mode`, plus custom
user-editable habits) stored in PostgreSQL `system_config`, while keeping legacy
`RitualHistory` synchronization working seamlessly for Arena XP integration.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
import uuid

from v2.backend.core.timeutil import IST, now_ist
from v2.backend.services.config import load_config, save_config
from v2.backend.services.db import (
    db_get_config,
    db_get_ritual_history,
    db_get_ritual_status,
    db_save_ritual_status,
    db_set_config,
)

logger = logging.getLogger("omnidash.v2.habits")

_MILESTONES_KEY = "workspace_milestones"
_HABIT_CONFIG_KEY = "habit_config"
_HABIT_LOG_PREFIX = "habit_logs:"
_HABIT_HISTORY_INDEX_KEY = "habit_completed_dates"

LEGACY_RITUAL_IDS = ("math", "prob", "cp", "course")

DEFAULT_HABIT_CONFIG: Dict[str, Any] = {
    "active_mode": "contest",
    "modes": {
        "semester": {
            "id": "semester",
            "name": "Semester Mode",
            "description": "Balanced coursework, labs, coding practice & inbox triage",
            "items": [
                {
                    "id": "course",
                    "label": "Course Revision / Study",
                    "hint": "Logged focus block or lecture review",
                },
                {
                    "id": "assignments",
                    "label": "Assignments & Labs",
                    "hint": "Advance coursework, proofs, or lab deliverables",
                },
                {
                    "id": "cp",
                    "label": "Competitive Programming",
                    "hint": "Solve or upsolve 1 coding problem",
                },
                {
                    "id": "triage",
                    "label": "Inbox & Schedule Triage",
                    "hint": "Process class emails, deadlines & notes",
                },
            ],
        },
        "contest": {
            "id": "contest",
            "name": "Contest Prep Mode",
            "description": "High-intensity quant puzzles, speed math, CP & coursework",
            "items": [
                {
                    "id": "math",
                    "label": "Mental Math Sprint",
                    "hint": "Zetamac arithmetic practice",
                },
                {
                    "id": "prob",
                    "label": "Quant & Probability Puzzle",
                    "hint": "Solve or review a daily puzzle",
                },
                {
                    "id": "cp",
                    "label": "Competitive Programming",
                    "hint": "Daily Codeforces, AtCoder or LeetCode problem",
                },
                {
                    "id": "course",
                    "label": "Course Revision / Study",
                    "hint": "Logged focus block or lecture prep",
                },
            ],
        },
        "builder": {
            "id": "builder",
            "name": "Builder / Project Mode",
            "description": "Deep shipping blocks, commits, reading & academic check-in",
            "items": [
                {
                    "id": "ship",
                    "label": "Deep Build Block",
                    "hint": "60+ minutes uninterrupted systems/project engineering",
                },
                {
                    "id": "commits",
                    "label": "Code, Tests & PRs",
                    "hint": "Ship meaningful diffs and verify test coverage",
                },
                {
                    "id": "docs",
                    "label": "Architecture & Papers",
                    "hint": "Read technical RFCs, papers, or codebase internals",
                },
                {
                    "id": "course",
                    "label": "Core Study Check-in",
                    "hint": "Keep semester classes and deadlines current",
                },
            ],
        },
    },
}


def _slugify_id(raw: str, prefix: str = "item") -> str:
    cleaned = re.sub(r"[^a-z0-9_]+", "_", (raw or "").strip().lower()).strip("_")
    if cleaned:
        return cleaned[:32]
    return f"{prefix}_{uuid.uuid4().hex[:6]}"


# ==============================================================================
# Custom Milestones
# ==============================================================================


def get_milestones() -> List[Dict[str, Any]]:
    """Loads custom countdown milestones from DB, auto-seeding from app config if empty."""
    stored = db_get_config(_MILESTONES_KEY, default=None)
    if isinstance(stored, list) and len(stored) > 0:
        valid = [m for m in stored if isinstance(m, dict) and m.get("title") and m.get("target_date")]
        if valid:
            if not any(bool(m.get("is_primary")) for m in valid):
                valid[0]["is_primary"] = True
            return valid

    cfg = load_config()
    seed = [
        {
            "id": "ms-primary",
            "title": str(cfg.get("intern_target_title") or "Target Milestone"),
            "target_date": str(cfg.get("intern_target_date") or "2027-08-01T00:00:00+05:30"),
            "category": "career",
            "is_primary": True,
        }
    ]
    db_set_config(_MILESTONES_KEY, seed)
    return seed


def save_milestones(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Validates and persists custom milestones and syncs primary milestone into main config."""
    normalized: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    for idx, raw in enumerate(items or []):
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title") or "").strip()[:180]
        target_date = str(raw.get("target_date") or "").strip()[:64]
        if not title or not target_date:
            continue
        mid = str(raw.get("id") or "").strip() or f"ms-{uuid.uuid4().hex[:8]}"
        if mid in seen_ids:
            mid = f"{mid}-{idx}"
        seen_ids.add(mid)
        category = str(raw.get("category") or "goal").strip().lower()[:32] or "goal"
        normalized.append(
            {
                "id": mid,
                "title": title,
                "target_date": target_date,
                "category": category,
                "is_primary": bool(raw.get("is_primary", False)),
            }
        )

    if not normalized:
        raise ValueError("At least one valid milestone with title and target_date is required")

    primary_found = False
    for m in normalized:
        if m["is_primary"] and not primary_found:
            primary_found = True
        else:
            m["is_primary"] = False
    if not primary_found:
        normalized[0]["is_primary"] = True

    db_set_config(_MILESTONES_KEY, normalized)

    primary = next((m for m in normalized if m["is_primary"]), normalized[0])
    save_config(
        {
            "intern_target_title": primary["title"],
            "intern_target_date": primary["target_date"],
        }
    )
    return normalized


# ==============================================================================
# Focus Modes & Configurable Daily Habits
# ==============================================================================


def get_habit_config() -> Dict[str, Any]:
    """Loads DB habit configuration (active focus mode + mode checklists), auto-seeding defaults."""
    stored = db_get_config(_HABIT_CONFIG_KEY, default=None)
    if isinstance(stored, dict) and isinstance(stored.get("modes"), dict) and stored["modes"]:
        cfg = deepcopy(DEFAULT_HABIT_CONFIG)
        # Overlay stored modes while keeping curated presets available if not overridden
        for mode_id, mode_obj in stored["modes"].items():
            if isinstance(mode_obj, dict) and isinstance(mode_obj.get("items"), list):
                cfg["modes"][mode_id] = {
                    "id": str(mode_obj.get("id") or mode_id),
                    "name": str(mode_obj.get("name") or mode_id.title()),
                    "description": str(mode_obj.get("description") or ""),
                    "items": [
                        {
                            "id": str(it.get("id") or _slugify_id(str(it.get("label") or ""))),
                            "label": str(it.get("label") or "").strip()[:120],
                            "hint": str(it.get("hint") or "").strip()[:200],
                        }
                        for it in mode_obj["items"]
                        if isinstance(it, dict) and str(it.get("label") or "").strip()
                    ],
                }
        active = str(stored.get("active_mode") or "contest")
        cfg["active_mode"] = active if active in cfg["modes"] else next(iter(cfg["modes"]))
        return cfg

    seed = deepcopy(DEFAULT_HABIT_CONFIG)
    db_set_config(_HABIT_CONFIG_KEY, seed)
    return seed


def set_active_habit_mode(mode_id: str) -> Dict[str, Any]:
    """Switches the active daily habit focus mode."""
    cfg = get_habit_config()
    clean_mode = (mode_id or "").strip().lower()
    if clean_mode not in cfg["modes"]:
        raise ValueError(f"Unknown habit mode: {mode_id!r}")
    cfg["active_mode"] = clean_mode
    db_set_config(_HABIT_CONFIG_KEY, cfg)
    return get_habit_status()


def update_mode_habits(
    mode_id: str,
    items: List[Dict[str, Any]],
    *,
    mode_name: Optional[str] = None,
    description: Optional[str] = None,
) -> Dict[str, Any]:
    """Replaces or creates a mode's configurable habit list."""
    cfg = get_habit_config()
    clean_mode = _slugify_id(mode_id, prefix="mode")

    clean_items: List[Dict[str, str]] = []
    seen_ids: set[str] = set()
    for idx, raw in enumerate(items or []):
        if not isinstance(raw, dict):
            continue
        label = str(raw.get("label") or "").strip()[:120]
        if not label:
            continue
        raw_id = str(raw.get("id") or "").strip().lower()
        hid = _slugify_id(raw_id or label, prefix="habit")
        if hid in seen_ids:
            hid = f"{hid}_{idx}"
        seen_ids.add(hid)
        clean_items.append(
            {
                "id": hid,
                "label": label,
                "hint": str(raw.get("hint") or "").strip()[:200],
            }
        )

    if not clean_items:
        raise ValueError("A habit mode must contain at least one habit item")

    existing = cfg["modes"].get(clean_mode) or {}
    cfg["modes"][clean_mode] = {
        "id": clean_mode,
        "name": (mode_name or existing.get("name") or clean_mode.replace("_", " ").title()).strip()[:80],
        "description": (
            description if description is not None else existing.get("description") or ""
        ).strip()[:200],
        "items": clean_items,
    }
    cfg["active_mode"] = clean_mode
    db_set_config(_HABIT_CONFIG_KEY, cfg)
    return get_habit_status()


def _calculate_combined_streak(as_of_date: str) -> int:
    completed_dates_list = db_get_config(_HABIT_HISTORY_INDEX_KEY, default=[])
    completed_dates = set(str(d) for d in (completed_dates_list or []))

    # Include legacy completed dates (db_get_ritual_history returns {date_str: bool})
    for date_key, is_done in (db_get_ritual_history() or {}).items():
        if is_done:
            completed_dates.add(str(date_key))

    streak = 0
    cur_date = datetime.strptime(as_of_date, "%Y-%m-%d").date()
    if as_of_date in completed_dates:
        streak += 1
        cur_date -= timedelta(days=1)
    else:
        cur_date -= timedelta(days=1)

    while cur_date.strftime("%Y-%m-%d") in completed_dates:
        streak += 1
        cur_date -= timedelta(days=1)
    return streak


def _update_completed_date_index(target_date: str, is_completed: bool) -> None:
    raw = db_get_config(_HABIT_HISTORY_INDEX_KEY, default=[])
    dates = set(str(d) for d in (raw if isinstance(raw, list) else []))
    if is_completed:
        dates.add(target_date)
    else:
        dates.discard(target_date)
    db_set_config(_HABIT_HISTORY_INDEX_KEY, sorted(dates)[-365:])


def get_habit_status(target_date: Optional[str] = None) -> Dict[str, Any]:
    """
    Returns unified status for active focus mode + habits + completions + streak,
    combining DB `habit_logs:{date}` with any Arena auto-marks in `RitualHistory`.
    """
    date_str = target_date or now_ist().strftime("%Y-%m-%d")
    cfg = get_habit_config()
    active_mode = cfg["active_mode"]
    mode_obj = cfg["modes"][active_mode]
    mode_items = mode_obj["items"]

    legacy_status = db_get_ritual_status(date_str)
    legacy_commitments = legacy_status.get("commitments") or {}

    stored_log = db_get_config(f"{_HABIT_LOG_PREFIX}{date_str}", default=None)
    stored_map: Dict[str, bool] = {}
    if isinstance(stored_log, dict) and isinstance(stored_log.get("commitments"), dict):
        stored_map = {str(k): bool(v) for k, v in stored_log["commitments"].items()}

    commitments: Dict[str, bool] = {}
    # Always preserve legacy keys cleanly while letting active mode habits drive the checklist
    for lid in LEGACY_RITUAL_IDS:
        commitments[lid] = bool(legacy_commitments.get(lid, False) or stored_map.get(lid, False))

    for item in mode_items:
        hid = item["id"]
        if hid in LEGACY_RITUAL_IDS:
            commitments[hid] = bool(legacy_commitments.get(hid, False) or stored_map.get(hid, False))
        else:
            commitments[hid] = bool(stored_map.get(hid, False))

    active_ids = [it["id"] for it in mode_items]
    count = sum(1 for hid in active_ids if commitments.get(hid, False))
    total = len(active_ids)
    completed = total > 0 and count == total

    if completed:
        _update_completed_date_index(date_str, True)

    streak = _calculate_combined_streak(date_str)
    modes_summary = [
        {
            "id": m["id"],
            "name": m["name"],
            "description": m.get("description", ""),
            "count": len(m.get("items", [])),
        }
        for m in cfg["modes"].values()
    ]

    return {
        "date": date_str,
        "active_mode": active_mode,
        "mode_name": mode_obj["name"],
        "mode_description": mode_obj.get("description", ""),
        "modes": modes_summary,
        "habits": mode_items,
        "commitments": commitments,
        "count": count,
        "total": total,
        "completed": completed,
        "streak": streak,
        "history": legacy_status.get("history", []),
    }


def toggle_habit_item(
    item_id: str,
    target_date: Optional[str] = None,
) -> Tuple[bool, Dict[str, Any]]:
    """Toggles a habit item in today's active mode (or legacy key) and syncs `RitualHistory`."""
    clean_id = (item_id or "").strip().lower()
    date_str = target_date or now_ist().strftime("%Y-%m-%d")

    status = get_habit_status(date_str)
    valid_ids = {h["id"] for h in status["habits"]} | set(LEGACY_RITUAL_IDS)
    if clean_id not in valid_ids:
        return False, {"detail": f"Unknown habit item {item_id!r}"}

    commitments = dict(status["commitments"])
    new_val = not bool(commitments.get(clean_id, False))
    commitments[clean_id] = new_val

    stored_log = db_get_config(f"{_HABIT_LOG_PREFIX}{date_str}", default={})
    log_map = dict(stored_log.get("commitments") or {}) if isinstance(stored_log, dict) else {}
    log_map[clean_id] = new_val

    db_set_config(
        f"{_HABIT_LOG_PREFIX}{date_str}",
        {
            "date": date_str,
            "active_mode": status["active_mode"],
            "commitments": log_map,
            "updated_at": datetime.now(IST).isoformat(),
        },
    )

    # Sync legacy columns cleanly if this item is one of the 4 classic columns
    if clean_id in LEGACY_RITUAL_IDS:
        db_save_ritual_status(
            target_date=date_str,
            math=bool(commitments.get("math", False)),
            prob=bool(commitments.get("prob", False)),
            cp=bool(commitments.get("cp", False)),
            course=bool(commitments.get("course", False)),
        )

    updated = get_habit_status(date_str)
    _update_completed_date_index(date_str, bool(updated["completed"]))
    updated["streak"] = _calculate_combined_streak(date_str)
    return True, updated
