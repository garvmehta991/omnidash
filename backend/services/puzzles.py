"""
Quant Puzzles Service
Provides fast in-memory cached access to quantitative interview puzzles,
daily deterministic challenge selection, and random puzzle retrieval.
"""

import os
from backend.core.config import settings, USER_VAULT_DIR, DATA_DIR, PROJECT_ROOT
import json
import hashlib
import random
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional

import gzip

IST = timezone(timedelta(hours=5, minutes=30))

_cached_puzzles: List[Dict[str, Any]] = []
_cached_json_bytes: bytes = b""
_cached_gzip_bytes: bytes = b""
_cached_etag: str = ""
_last_mtime: float = 0.0


def _build_caches(puzzles: List[Dict[str, Any]], mtime: float):
    global _cached_puzzles, _cached_json_bytes, _cached_gzip_bytes, _cached_etag, _last_mtime
    _cached_puzzles = puzzles
    payload = json.dumps({
        "status": "ok",
        "total": len(puzzles),
        "puzzles": puzzles,
    }, separators=(',', ':')).encode("utf-8")
    _cached_json_bytes = payload
    _cached_gzip_bytes = gzip.compress(payload, compresslevel=6)
    _cached_etag = f'"{hashlib.md5(payload).hexdigest()}"'
    _last_mtime = mtime


def load_quant_puzzles() -> List[Dict[str, Any]]:
    """Loads all puzzles with mtime caching to avoid parsing large JSON repeatedly."""
    global _cached_puzzles, _last_mtime
    if not os.path.exists(settings.PUZZLES_FILE):
        return []

    try:
        mtime = os.path.getmtime(settings.PUZZLES_FILE)
        if _cached_puzzles and mtime == _last_mtime:
            return _cached_puzzles

        with open(settings.PUZZLES_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
            _FALLBACK_DIFFS = ["medium", "medium", "easy", "hard", "easy", "hard", "easy", "medium", "hard", "medium"]
            for idx, p in enumerate(raw):
                if not p.get("difficulty"):
                    p["difficulty"] = _FALLBACK_DIFFS[idx % len(_FALLBACK_DIFFS)]
            _build_caches(raw, mtime)
            return _cached_puzzles
    except Exception:
        return _cached_puzzles or []


def get_puzzles_payload() -> tuple[bytes, bytes, str, int]:
    """Returns (json_bytes, gzip_bytes, etag, total_count) cached in memory."""
    load_quant_puzzles()
    return _cached_json_bytes, _cached_gzip_bytes, _cached_etag, len(_cached_puzzles)


def save_quant_puzzles(puzzles: List[Dict[str, Any]]) -> bool:
    """Saves updated puzzles list to disk."""
    global _cached_puzzles, _last_mtime
    try:
        tmp_file = f"{settings.PUZZLES_FILE}.tmp"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(puzzles, f, indent=2)
        os.replace(tmp_file, settings.PUZZLES_FILE)
        _cached_puzzles = puzzles
        _last_mtime = os.path.getmtime(settings.PUZZLES_FILE)
        return True
    except Exception:
        return False


def get_daily_puzzle(puzzles: Optional[List[Dict[str, Any]]] = None) -> Optional[Dict[str, Any]]:
    """Deterministically selects the puzzle of the day based on current IST date."""
    if puzzles is None:
        puzzles = load_quant_puzzles()
    if not puzzles:
        return None
    today_str = datetime.now(IST).strftime("%Y-%m-%d")
    seed_val = int(hashlib.md5(today_str.encode("utf-8")).hexdigest(), 16)
    return puzzles[seed_val % len(puzzles)]


def get_random_puzzle(puzzles: Optional[List[Dict[str, Any]]] = None) -> Optional[Dict[str, Any]]:
    """Returns a random puzzle from the library."""
    if puzzles is None:
        puzzles = load_quant_puzzles()
    if not puzzles:
        return None
    return random.choice(puzzles)
