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
import gzip
from datetime import datetime
from typing import List, Dict, Any, Optional

from backend.core.timeutil import IST
from backend.core.io import atomic_write_json, safe_read_json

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

        raw = safe_read_json(settings.PUZZLES_FILE, default=[])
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
    """Saves updated puzzles list to disk atomically."""
    global _cached_puzzles, _last_mtime
    ok = atomic_write_json(settings.PUZZLES_FILE, puzzles, indent=2)
    if ok:
        _cached_puzzles = puzzles
        try:
            _last_mtime = os.path.getmtime(settings.PUZZLES_FILE)
        except OSError:
            pass
        return True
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


def get_puzzle_reviews() -> Dict[str, Any]:
    """Loads spaced-repetition SM-2 review progress from SQLite."""
    from backend.services.db import db_get_config
    res = db_get_config("puzzle_reviews", default={})
    return res if isinstance(res, dict) else {}


def save_puzzle_reviews(reviews: Dict[str, Any]) -> Dict[str, Any]:
    """Persists spaced-repetition SM-2 review progress into SQLite."""
    from backend.services.db import db_set_config
    if not isinstance(reviews, dict):
        reviews = {}
    db_set_config("puzzle_reviews", reviews)
    return reviews

