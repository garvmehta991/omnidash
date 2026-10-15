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


_config_lock = threading.RLock()


def _atomic_json_dump(filepath: str, data: Any) -> bool:
    """Atomically writes JSON data to disk using a temporary file and fsync."""
    tmp_path = f"{filepath}.tmp.{os.getpid()}"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, filepath)
        return True
    except Exception as e:
        logger.error("Atomic write failed for %s: %s", filepath, e)
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        return False


def load_config() -> Dict[str, Any]:
    """Loads system configuration with environment variable fallbacks."""
    default_config = {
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
                            default_config["handles"].update(v)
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


_last_courses_mtime = 0.0
_last_deadlines_mtime = 0.0


def load_courses() -> Dict[str, Any]:
    """Loads course link definitions from SQLite, syncing from JSON if file modified."""
    global _last_courses_mtime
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
        if os.path.exists(settings.COURSES_FILE):
            mtime = os.path.getmtime(settings.COURSES_FILE)
            if _last_courses_mtime == 0.0:
                _last_courses_mtime = mtime
            elif mtime != _last_courses_mtime:
                try:
                    with open(settings.COURSES_FILE, "r", encoding="utf-8") as f:
                        c_data = json.load(f)
                        db_save_courses(c_data)
                        _last_courses_mtime = mtime
                        return c_data
                except Exception as e:
                    logger.warning("Could not sync courses.json to db: %s", e)

        try:
            db_c = db_load_courses()
            if db_c:
                return db_c
        except Exception as e:
            logger.warning("SQLite db_load_courses error, falling back: %s", e)

        if os.path.exists(settings.COURSES_FILE):
            try:
                with open(settings.COURSES_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass

        return default_courses


def save_courses(courses: Dict[str, Any]) -> bool:
    """Saves course links to SQLite and courses.json atomically."""
    global _last_courses_mtime
    with _config_lock:
        db_save_courses(courses)
        ok = _atomic_json_dump(settings.COURSES_FILE, courses)
        if ok and os.path.exists(settings.COURSES_FILE):
            _last_courses_mtime = os.path.getmtime(settings.COURSES_FILE)
        return ok


def load_deadlines(max_completed_age_days: Optional[int] = 120) -> List[Dict[str, Any]]:
    """Loads sorted academic deadlines from SQLite, syncing from JSON if modified."""
    global _last_deadlines_mtime
    with _config_lock:
        if os.path.exists(settings.DEADLINES_FILE):
            mtime = os.path.getmtime(settings.DEADLINES_FILE)
            if _last_deadlines_mtime == 0.0:
                _last_deadlines_mtime = mtime
            elif mtime != _last_deadlines_mtime:
                try:
                    with open(settings.DEADLINES_FILE, "r", encoding="utf-8") as f:
                        items = json.load(f)
                        db_save_deadlines(items)
                        _last_deadlines_mtime = mtime
                except Exception as e:
                    logger.warning("Could not sync deadlines.json to db: %s", e)

        try:
            db_d = db_load_deadlines(max_completed_age_days=max_completed_age_days)
            if db_d:
                return db_d
        except Exception as e:
            logger.warning("SQLite db_load_deadlines error, falling back: %s", e)

        if os.path.exists(settings.DEADLINES_FILE):
            try:
                with open(settings.DEADLINES_FILE, "r", encoding="utf-8") as f:
                    fallback_data = json.load(f)
                    if isinstance(fallback_data, list):
                        return fallback_data
            except Exception:
                pass

        return []


def save_deadlines(deadlines: List[Dict[str, Any]]) -> bool:
    """Saves academic deadlines to SQLite and disk atomically."""
    global _last_deadlines_mtime
    with _config_lock:
        db_save_deadlines(deadlines)
        ok = _atomic_json_dump(settings.DEADLINES_FILE, deadlines)
        if ok and os.path.exists(settings.DEADLINES_FILE):
            _last_deadlines_mtime = os.path.getmtime(settings.DEADLINES_FILE)
        return ok


def toggle_deadline(dl_id: str) -> Optional[Dict[str, Any]]:
    """Toggles completion state of a deadline by ID."""
    with _config_lock:
        return db_toggle_deadline(dl_id)


def delete_deadline(dl_id: str) -> bool:
    """Deletes a deadline by ID."""
    with _config_lock:
        return db_delete_deadline(dl_id)
