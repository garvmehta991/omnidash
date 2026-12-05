"""
OmniDash Mental Math Mastery Service
Manages persistent exhaustive mastery tracking for Zetamac and mental math modes.
"""

import os
import threading
import time
from typing import Any, Dict, Optional, Tuple
from backend.core.config import settings
from backend.core.io import atomic_write_json, safe_read_json

UNIVERSE_SIZES = {
    "easy": 64,
    "tables12": 121,
    "zetamac_mul": 1089,
    "zetamac_div": 1089,
    "zetamac_add": 9801,
    "zetamac_sub": 9801,
}

DEFAULT_MATH_MASTERY: Dict[str, Any] = {
    "version": 2,
    "activeMode": "easy",
    "modes": {
        "easy": {
            "lap": 1,
            "mastered": {},
            "struggled": {},
            "lapHistory": [],
        },
        "tables12": {
            "lap": 1,
            "mastered": {},
            "struggled": {},
            "lapHistory": [],
        },
        "zetamac_mul": {
            "lap": 1,
            "mastered": {},
            "struggled": {},
            "lapHistory": [],
        },
        "zetamac_div": {
            "lap": 1,
            "mastered": {},
            "struggled": {},
            "lapHistory": [],
        },
        "zetamac_add": {
            "lap": 1,
            "mastered": {},
            "struggled": {},
            "lapHistory": [],
        },
        "zetamac_sub": {
            "lap": 1,
            "mastered": {},
            "struggled": {},
            "lapHistory": [],
        },
    },
}

_math_lock = threading.RLock()


def load_math_mastery() -> Dict[str, Any]:
    """Loads persistent mental math mastery data from disk."""
    file_path = settings.MATH_MASTERY_FILE
    data_dir = os.path.dirname(file_path)
    if data_dir:
        os.makedirs(data_dir, exist_ok=True)

    with _math_lock:
        data = safe_read_json(file_path, default=None)
        if isinstance(data, dict):
            # Ensure all standard modes exist
            merged = dict(DEFAULT_MATH_MASTERY)
            modes = merged.get("modes", {})
            user_modes = data.get("modes", {})
            for m_key, m_default in DEFAULT_MATH_MASTERY["modes"].items():
                if m_key in user_modes and isinstance(user_modes[m_key], dict):
                    m_state = dict(m_default)
                    m_state.update(user_modes[m_key])
                    modes[m_key] = m_state
                else:
                    modes[m_key] = dict(m_default)
            merged["modes"] = modes
            if "activeMode" in data:
                merged["activeMode"] = data["activeMode"]
            return merged
        return dict(DEFAULT_MATH_MASTERY)


def save_math_mastery(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Saves updated mental math mastery data atomically."""
    file_path = settings.MATH_MASTERY_FILE
    data_dir = os.path.dirname(file_path)
    if data_dir:
        os.makedirs(data_dir, exist_ok=True)

    with _math_lock:
        current = load_math_mastery()
        if isinstance(payload, dict):
            if "activeMode" in payload and str(payload["activeMode"]) in UNIVERSE_SIZES:
                current["activeMode"] = str(payload["activeMode"])
            
            incoming_modes = payload.get("modes", {})
            if isinstance(incoming_modes, dict):
                for m_key, m_val in incoming_modes.items():
                    if m_key in current["modes"] and isinstance(m_val, dict):
                        # Merge mastered IDs dictionary
                        if "mastered" in m_val and isinstance(m_val["mastered"], dict):
                            current["modes"][m_key]["mastered"].update(m_val["mastered"])
                        if "struggled" in m_val and isinstance(m_val["struggled"], dict):
                            current["modes"][m_key]["struggled"].update(m_val["struggled"])
                        if "lap" in m_val and isinstance(m_val["lap"], int):
                            current["modes"][m_key]["lap"] = m_val["lap"]
                        if "lapHistory" in m_val and isinstance(m_val["lapHistory"], list):
                            current["modes"][m_key]["lapHistory"] = m_val["lapHistory"]

        atomic_write_json(file_path, current, indent=2)
        return current


def reset_math_mode_lap(mode_id: str, force: bool = False) -> Tuple[bool, str, Dict[str, Any]]:
    """
    Resets a completed mental math mode to begin the next Lap.
    Strictly locked: Cannot be reset unless 100% complete (unless force=True).
    """
    if mode_id not in UNIVERSE_SIZES:
        return False, f"Unknown mode '{mode_id}'", {}

    target_total = UNIVERSE_SIZES[mode_id]
    with _math_lock:
        state = load_math_mastery()
        mode_data = state["modes"].get(mode_id, {})
        mastered = mode_data.get("mastered", {})
        mastered_count = len(mastered)

        if not force and mastered_count < target_total:
            return False, f"Mode '{mode_id}' is locked: {mastered_count}/{target_total} mastered. 100% completion required to reset.", state

        # Calculate lap summary stats before clearing
        times = [v.get("time", 0) for v in mastered.values() if isinstance(v, dict) and "time" in v]
        avg_time = round(sum(times) / len(times), 2) if times else 0.0

        current_lap = mode_data.get("lap", 1)
        lap_entry = {
            "lap": current_lap,
            "completedAt": int(time.time()),
            "totalSolved": mastered_count,
            "avgTimeSec": avg_time,
        }

        history = mode_data.get("lapHistory", [])
        history.append(lap_entry)

        # Reset mode for next lap
        mode_data["lap"] = current_lap + 1
        mode_data["mastered"] = {}
        mode_data["struggled"] = {}
        mode_data["lapHistory"] = history
        state["modes"][mode_id] = mode_data

        atomic_write_json(settings.MATH_MASTERY_FILE, state, indent=2)
        return True, f"Lap {current_lap} complete! Starting Lap {current_lap + 1}.", state
