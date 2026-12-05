"""
Configuration, Courses & Academic Deadlines Service
Manages local JSON stores with schema validation and safe atomic writes.
"""

import os
import json
import logging
import threading
from typing import Dict, List, Any, Optional

from v2.backend.core.config import settings
from v2.backend.core.io import atomic_write_json
from v2.backend.services.db import (
    db_create_deadline,
    db_delete_course,
    db_delete_deadline,
    db_get_app_state,
    db_load_courses,
    db_load_deadlines,
    db_save_courses,
    db_save_deadlines,
    db_set_app_state,
    db_toggle_deadline,
    db_update_deadline,
    db_upsert_course,
)

logger = logging.getLogger("omnidash.config")

_config_lock = threading.RLock()


def load_config() -> Dict[str, Any]:
    """Loads system configuration with environment variable fallbacks."""
    default_config: Dict[str, Any] = {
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
        loaded_from_file = False
        if os.path.exists(settings.CONFIG_FILE):
            try:
                with open(settings.CONFIG_FILE, "r", encoding="utf-8") as f:
                    user_cfg = json.load(f)
                    if isinstance(user_cfg, dict):
                        loaded_from_file = True
                        for k, v in user_cfg.items():
                            if k == "handles" and isinstance(v, dict):
                                handles = default_config.get("handles")
                                if isinstance(handles, dict):
                                    handles.update(v)
                            elif v is not None:
                                default_config[k] = v
            except Exception as e:
                logger.warning("Could not read config.json: %s", e)
        if not loaded_from_file:
            try:
                pg_cfg = db_get_app_state("app_config", default=None)
                if not isinstance(pg_cfg, dict):
                    pg_cfg = db_get_app_state("config", default=None)
                if isinstance(pg_cfg, dict):
                    for k, v in pg_cfg.items():
                        if k == "handles" and isinstance(v, dict):
                            handles = default_config.get("handles")
                            if isinstance(handles, dict):
                                handles.update(v)
                        elif v is not None:
                            default_config[k] = v
            except Exception as e:
                logger.debug("PostgreSQL app_state_kv config lookup skipped: %s", e)

    return default_config


ALLOWED_USER_CONFIG_KEYS = {
    "cf_handle",
    "display_name",
    "batch",
    "target_role",
    "handles",
    "intern_target_date",
    "intern_target_title",
    "intern_target_compensation",
    "refresh_interval_seconds",
}


def save_config(new_cfg: Dict[str, Any], allow_internal: bool = False) -> bool:
    """Updates and saves config atomically to PostgreSQL app_state_kv and runtime config.json."""
    with _config_lock:
        try:
            cfg = load_config()
            filtered_cfg = (
                new_cfg
                if allow_internal
                else {k: v for k, v in new_cfg.items() if k in ALLOWED_USER_CONFIG_KEYS}
            )
            cfg.update(filtered_cfg)
            ok = atomic_write_json(settings.CONFIG_FILE, cfg, indent=2)
            try:
                db_set_app_state("app_config", cfg)
            except Exception as exc:
                logger.debug("PostgreSQL config upsert skipped: %s", exc)
            return ok
        except Exception as e:
            logger.error("Failed to save config.json: %s", e)
            return False


def load_courses() -> Dict[str, Any]:
    """Loads course link definitions from SQLite database (authoritative source)."""
    default_courses = {
        "MSO-103": {"url": "https://drive.google.com/drive/folders/1F-F5U5-77YSIRBcquPcS13yukOvNPTO0", "name": "Optimisation Models for Managers"},
        "HSS-210": {"url": "https://drive.google.com/drive/folders/1etLbPzgBDjBldg7mjm5v9mOSMtwN2Wy6", "name": "Personality, Self & Consciousness"},
        "MAB-103": {"url": "https://drive.google.com/drive/folders/1hZAbn1MlG-YKuCtMAriFOZ7gWQtns3B3", "name": "Numerical Methods"},
        "MSI-101": {"url": "https://drive.google.com/drive/folders/1wdYSCK3EbwrjwWvIp3vmHLhyyfjsku2n", "name": "Fundamentals of Management"},
        "CSC-203": {"url": "https://drive.google.com/drive/folders/19SDBc8MXZFFd-6PXlDHzcxv_TqGYdQE_", "name": "Design and Analysis of Algorithms"},
        "CSC-201": {"url": "https://drive.google.com/drive/folders/13nTlyopSL0ovlQCfjAWjDogv0Gbo_VAe", "name": "Computer Organization & Architecture"},
        "CST-107": {"url": "https://drive.google.com/drive/folders/1vWeVAnN_JIt9lAeGtuGHQd9VmHTVu7tW", "name": "Cryptography"},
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


def delete_course(course_code: str) -> bool:
    """Deletes a course from SQLite database."""
    with _config_lock:
        try:
            return db_delete_course(course_code)
        except Exception as e:
            logger.error("Failed to delete course %s from SQLite: %s", course_code, e)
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


def create_deadline(
    dl_id: str,
    title: str,
    course: str = "",
    due_date: str = "",
    completed: bool = False,
) -> Dict[str, Any]:
    """Creates a single academic deadline atomically."""
    with _config_lock:
        return db_create_deadline(
            dl_id=dl_id,
            title=title,
            course=course,
            due_date=due_date,
            completed=completed,
        )


def update_deadline(
    dl_id: str,
    *,
    title: Optional[str] = None,
    course: Optional[str] = None,
    due_date: Optional[str] = None,
    completed: Optional[bool] = None,
) -> Optional[Dict[str, Any]]:
    """Updates fields on an existing academic deadline."""
    with _config_lock:
        return db_update_deadline(
            dl_id,
            title=title,
            course=course,
            due_date=due_date,
            completed=completed,
        )


def upsert_course(code: str, name: str, url: str = "") -> Dict[str, Any]:
    """Creates or updates a single course entry."""
    with _config_lock:
        return db_upsert_course(code=code, name=name, url=url)


def toggle_deadline(dl_id: str) -> Optional[Dict[str, Any]]:
    """Toggles completion state of a deadline by ID."""
    with _config_lock:
        return db_toggle_deadline(dl_id)


def delete_deadline(dl_id: str) -> bool:
    """Deletes a deadline by ID."""
    with _config_lock:
        return db_delete_deadline(dl_id)

