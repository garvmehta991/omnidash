"""
Configuration, Courses & Academic Deadlines Service
Manages local JSON stores with schema validation and safe atomic writes.
"""

import os
from backend.core.config import settings, USER_VAULT_DIR, DATA_DIR, PROJECT_ROOT
import json
import logging
import threading
from typing import Dict, List, Any, Optional

logger = logging.getLogger("omnidash.config")


from backend.core.io import atomic_write_json

_config_lock = threading.RLock()


def _atomic_json_dump(filepath: str, data: Any) -> bool:
    """Atomically writes JSON data to disk using atomic_write_json with fsync."""
    return atomic_write_json(filepath, data, indent=2)


def load_config() -> Dict[str, Any]:
    """Loads system configuration with environment variable fallbacks."""
    default_config: Dict[str, Any] = {
        "clist_username": os.environ.get("CLIST_USERNAME", ""),
        "clist_api_key": os.environ.get("CLIST_API_KEY", ""),
        "cf_handle": os.environ.get("CF_HANDLE", "garvmehta991"),
        "server_host": os.environ.get("HOST", "0.0.0.0"),
        "server_port": int(os.environ.get("PORT", "5000")),
        "refresh_interval_seconds": int(os.environ.get("REFRESH_INTERVAL", "600")),
        "intern_target_date": "2027-08-01T00:00:00+05:30",
        "intern_target_title": "Day-1 IIT Roorkee Intern Season (August 1, 2027)",
        "intern_target_compensation": "₹30L PIO • ₹80-90L PPO",
        "display_name": "Garv Mehta",
        "batch": "25CS2",
        "target_role": "High-Frequency Quantitative Trader & Core Systems Engineer",
        "handles": {
            "codeforces": "garvmehta991",
            "leetcode": "garvmehta991",
            "github": "garvmehta991",
            "atcoder": "garvmehta991",
            "codechef": "garvmehta991",
        },
    }

    with _config_lock:
        if os.path.exists(settings.CONFIG_FILE):
            try:
                with open(settings.CONFIG_FILE, "r", encoding="utf-8") as f:
                    user_cfg = json.load(f)
                    for k, v in user_cfg.items():
                        if k == "handles" and isinstance(v, dict):
                            handles = default_config.get("handles")
                            if isinstance(handles, dict):
                                handles.update(v)
                        elif v is not None:
                            default_config[k] = v
            except Exception as e:
                logger.warning("Could not read config.json: %s", e)

    return default_config


def save_config(new_cfg: Dict[str, Any]) -> bool:
    """Updates and saves config.json atomically."""
    with _config_lock:
        try:
            cfg = load_config()
            cfg.update(new_cfg)
            return _atomic_json_dump(settings.CONFIG_FILE, cfg)
        except Exception as e:
            logger.error("Failed to save config.json: %s", e)
            return False


from .db import (
    db_load_courses,
    db_save_courses,
    db_load_deadlines,
    db_save_deadlines,
    db_toggle_deadline,
    db_delete_deadline,
)


def load_courses() -> Dict[str, Any]:
    """Loads course link definitions from SQLite database (authoritative source)."""
    default_courses = {
        "MSO-103": {"url": "", "name": "Optimisation Models for Managers"},
        "HSS-210": {"url": "", "name": "Personality, Self & Consciousness"},
        "MAB-103": {"url": "", "name": "Numerical Methods"},
        "MSI-101": {"url": "", "name": "Fundamentals of Management"},
        "CSC-203": {"url": "", "name": "Design and Analysis of Algorithms"},
        "CSC-201": {"url": "", "name": "Computer Organization & Architecture"},
        "CST-107": {"url": "", "name": "Cryptography"},
    }
    with _config_lock:
        try:
            db_c = db_load_courses()
            if db_c:
                return db_c
        except Exception as e:
            logger.warning("SQLite db_load_courses error, falling back to defaults: %s", e)

        return default_courses


def save_courses(courses: Dict[str, Any]) -> bool:
    """Saves course links to SQLite database atomically."""
    with _config_lock:
        try:
            db_save_courses(courses)
            return True
        except Exception as e:
            logger.error("Failed to save courses to SQLite: %s", e)
            return False


def load_deadlines(max_completed_age_days: Optional[int] = 120) -> List[Dict[str, Any]]:
    """Loads sorted academic deadlines from SQLite database (authoritative source)."""
    with _config_lock:
        try:
            return db_load_deadlines(max_completed_age_days=max_completed_age_days)
        except Exception as e:
            logger.warning("SQLite db_load_deadlines error, falling back to empty list: %s", e)
            return []


def save_deadlines(deadlines: List[Dict[str, Any]]) -> bool:
    """Saves academic deadlines to SQLite database atomically."""
    with _config_lock:
        try:
            db_save_deadlines(deadlines)
            return True
        except Exception as e:
            logger.error("Failed to save deadlines to SQLite: %s", e)
            return False


def export_data_json() -> Dict[str, Any]:
    """Generates an on-demand export of all structured data from SQLite."""
    return {
        "config": load_config(),
        "courses": load_courses(),
        "deadlines": load_deadlines(max_completed_age_days=None),
    }


def toggle_deadline(dl_id: str) -> Optional[Dict[str, Any]]:
    """Toggles completion state of a deadline by ID."""
    with _config_lock:
        return db_toggle_deadline(dl_id)


def delete_deadline(dl_id: str) -> bool:
    """Deletes a deadline by ID."""
    with _config_lock:
        return db_delete_deadline(dl_id)

