"""
Quant Puzzles Service
Provides fast in-memory cached access to quantitative interview puzzles,
daily deterministic challenge selection, and random puzzle retrieval.
"""

import os
from v2.backend.core.config import settings
import json
import hashlib
import random
import gzip
from datetime import datetime
from typing import List, Dict, Any, Optional

from v2.backend.core.timeutil import IST
from v2.backend.core.io import atomic_write_json, safe_read_json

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


def compute_puzzle_id(title: str, question: str) -> str:
    """Computes a stable deterministic SHA-1 content hash from puzzle title and question."""
    content = ((title or "").strip() + (question or "").strip()).encode("utf-8")
    return hashlib.sha1(content).hexdigest()


def migrate_legacy_puzzle_identifier(identifier: Any, puzzles: Optional[List[Dict[str, Any]]] = None) -> Optional[str]:
    """
    Resolves a legacy puzzle identifier (positional integer index, legacy title, or sha1 hash)
    to its stable content-hash puzzle ID.
    """
    if identifier is None:
        return None
    raw_str = str(identifier).strip()
    if not raw_str:
        return None

    if puzzles is None:
        puzzles = load_quant_puzzles()

    # 1. Direct match on current stable IDs
    puzzles_by_id = {p["id"]: p for p in puzzles if "id" in p}
    if raw_str in puzzles_by_id:
        return raw_str

    # 2. Match by exact or normalized title
    raw_lower = raw_str.lower()
    for p in puzzles:
        p_title = (p.get("title") or "").strip().lower()
        if p_title and p_title == raw_lower:
            return p["id"]

    # 3. Match by 1-based positional index
    try:
        idx = int(raw_str)
        if 1 <= idx <= len(puzzles):
            return puzzles[idx - 1]["id"]
    except ValueError:
        pass

    return raw_str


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
            p["positional_id"] = idx + 1
            p["id"] = compute_puzzle_id(p.get("title", ""), p.get("question", ""))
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

