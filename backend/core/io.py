"""
OmniDash Core IO Utilities.
Provides robust atomic file writing with fsync and safe JSON loading.
"""

import json
import logging
import os
import tempfile
from typing import Any, Optional

logger = logging.getLogger("omnidash.io")


def atomic_write_json(path: str, data: Any, indent: int = 2) -> bool:
    """
    Atomically writes a JSON-serializable object to disk.
    Writes to a temporary file in the same directory, flushes, fsyncs,
    and replaces the target file atomically.
    """
    try:
        abs_path = os.path.abspath(path)
        dir_name = os.path.dirname(abs_path)
        os.makedirs(dir_name, exist_ok=True)

        tmp_fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=dir_name)
        try:
            with open(tmp_fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=indent)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, abs_path)
            return True
        except Exception:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise
    except Exception as e:
        logger.error("Failed atomic_write_json to %s: %s", path, e)
        return False


def safe_read_json(path: str, default: Any = None) -> Any:
    """
    Safely reads a JSON file from disk.
    If the file is missing or corrupt, logs a warning and returns default.
    """
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.warning("Corrupt or unreadable JSON file at %s: %s. Falling back to default.", path, e)
        return default
