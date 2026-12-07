"""
Quant Puzzles Service
Provides fast in-memory cached access to quantitative interview puzzles,
daily deterministic challenge selection, and random puzzle retrieval.
"""

import os
import time
from v2.backend.core.config import settings
import json
import hashlib
import random
import re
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


def get_due_puzzles(
    limit: int = 3,
    now_ts: Optional[int] = None,
) -> Dict[str, Any]:
    """Return up to `limit` SM-2 due puzzles, filled with deterministic unseen daily picks."""
    from v2.backend.services.db import compute_sm2_previews, db_list_mastered_puzzles

    clamped_limit = max(1, min(20, int(limit or 3)))
    ts = int(now_ts if now_ts is not None else time.time())
    all_puzzles = load_quant_puzzles()
    by_id = {p["id"]: p for p in all_puzzles if p.get("id")}

    srs_rows = db_list_mastered_puzzles()
    srs_by_id = {row["puzzle_id"]: row for row in srs_rows}

    due_existing: List[Dict[str, Any]] = []
    for row in srs_rows:
        pid = row["puzzle_id"]
        if pid not in by_id:
            continue
        next_at = int(row.get("next_review_at", 0) or 0)
        if next_at <= ts:
            item = dict(by_id[pid])
            item["srs"] = {
                "is_new": False,
                "ease_factor": float(row.get("ease_factor", 2.5)),
                "interval_days": int(row.get("interval_days", 1)),
                "repetitions": int(row.get("repetitions", 0)),
                "next_review_at": next_at,
                "last_quality": int(row.get("last_quality", 4)),
                "preview_intervals": compute_sm2_previews(
                    float(row.get("ease_factor", 2.5)),
                    int(row.get("interval_days", 1)),
                    int(row.get("repetitions", 0)),
                ),
            }
            due_existing.append(item)

    due_existing.sort(key=lambda x: x["srs"]["next_review_at"])
    selected: List[Dict[str, Any]] = due_existing[:clamped_limit]

    unseen = [p for p in all_puzzles if p.get("id") and p["id"] not in srs_by_id]
    new_added = 0
    if len(selected) < clamped_limit and unseen:
        today_str = datetime.now(IST).strftime("%Y-%m-%d")
        offset = int(hashlib.md5(today_str.encode("utf-8")).hexdigest(), 16) % len(unseen)
        rotated = unseen[offset:] + unseen[:offset]
        need = clamped_limit - len(selected)
        for p in rotated[:need]:
            item = dict(p)
            item["srs"] = {
                "is_new": True,
                "ease_factor": 2.5,
                "interval_days": 1,
                "repetitions": 0,
                "next_review_at": 0,
                "last_quality": 4,
                "preview_intervals": compute_sm2_previews(2.5, 1, 0),
            }
            selected.append(item)
            new_added += 1

    return {
        "due": selected,
        "due_count": len(due_existing),
        "new_count": new_added,
        "total_tracked": len(srs_by_id),
        "total_bank": len(all_puzzles),
    }


def _parse_fact_prompt(fact_key: str) -> Optional[Dict[str, Any]]:
    """Parse stored Mental Math fact keys (e.g. '12×7', '12*7', '84+39', '144÷12') into prompt & answer."""
    normalized = (
        str(fact_key or "")
        .replace("×", "*")
        .replace("x", "*")
        .replace("÷", "/")
        .replace("−", "-")
        .strip()
    )
    m = re.match(r"^\s*(-?\d+)\s*([+\-*/])\s*(-?\d+)\s*$", normalized)
    if not m:
        return None
    a = int(m.group(1))
    op = m.group(2)
    b = int(m.group(3))
    if op == "+":
        ans = a + b
        sym = "+"
    elif op == "-":
        ans = a - b
        sym = "−"
    elif op == "*":
        ans = a * b
        sym = "×"
    elif op == "/" and b != 0 and a % b == 0:
        ans = a // b
        sym = "÷"
    else:
        return None
    return {"key": fact_key, "prompt": f"{a} {sym} {b}", "answer": ans}


def get_daily_warmup_bundle(
    math_limit: int = 8,
    puzzle_limit: int = 2,
) -> Dict[str, Any]:
    """Assemble today's 10-Min Daily Warmup: weak/slow Mental Math facts + 2 due SM-2 Quant Puzzles."""
    from v2.backend.services.math import load_math_mastery

    math_state = load_math_mastery()
    active_mode = str(math_state.get("activeMode") or "zetamac_mul")
    modes = math_state.get("modes", {})

    facts: List[Dict[str, Any]] = []
    seen_prompts: set[str] = set()
    struggled_total = 0

    mode_order = [active_mode] + [m for m in modes.keys() if m != active_mode]
    for m_key in mode_order:
        m_data = modes.get(m_key, {}) if isinstance(modes.get(m_key), dict) else {}
        struggled = m_data.get("struggled", {})
        if isinstance(struggled, dict):
            struggled_total += len(struggled)
            for k, val in struggled.items():
                parsed = _parse_fact_prompt(k)
                if parsed and parsed["prompt"] not in seen_prompts:
                    seen_prompts.add(parsed["prompt"])
                    misses = int(val) if isinstance(val, (int, float)) else (
                        int(val.get("count", 1)) if isinstance(val, dict) else 1
                    )
                    facts.append({**parsed, "mode": m_key, "source": "struggled", "weight": misses})

    # Add slowest mastered facts (>= 2.5s) as reinforcement drills
    slow_candidates: List[tuple[float, str, Dict[str, Any]]] = []
    for m_key in mode_order:
        m_data = modes.get(m_key, {}) if isinstance(modes.get(m_key), dict) else {}
        mastered = m_data.get("mastered", {})
        if isinstance(mastered, dict):
            for k, val in mastered.items():
                sec = float(val.get("time", 0)) if isinstance(val, dict) else 0.0
                if sec >= 2.5:
                    parsed = _parse_fact_prompt(k)
                    if parsed and parsed["prompt"] not in seen_prompts:
                        slow_candidates.append((sec, m_key, parsed))

    slow_candidates.sort(key=lambda item: item[0], reverse=True)
    for sec, m_key, parsed in slow_candidates:
        if len(facts) >= math_limit:
            break
        if parsed["prompt"] not in seen_prompts:
            seen_prompts.add(parsed["prompt"])
            facts.append({**parsed, "mode": m_key, "source": "slow", "elapsed_sec": round(sec, 2)})

    # Deterministic daily fallback drills if user has < math_limit struggled/slow facts
    if len(facts) < math_limit:
        today_str = datetime.now(IST).strftime("%Y-%m-%d")
        rng = random.Random(int(hashlib.md5(f"warmup-{today_str}".encode("utf-8")).hexdigest(), 16))
        while len(facts) < math_limit:
            op_choice = rng.choice(["mult", "mult", "add", "sub", "div"])
            if op_choice == "mult":
                a, b = rng.randint(12, 29), rng.randint(11, 19)
                prompt, ans = f"{a} × {b}", a * b
                key = f"{a}×{b}"
            elif op_choice == "add":
                a, b = rng.randint(24, 98), rng.randint(27, 99)
                prompt, ans = f"{a} + {b}", a + b
                key = f"{a}+{b}"
            elif op_choice == "sub":
                b = rng.randint(18, 79)
                ans = rng.randint(22, 89)
                a = b + ans
                prompt, key = f"{a} − {b}", f"{a}-{b}"
            else:
                b, ans = rng.randint(6, 18), rng.randint(11, 24)
                a = b * ans
                prompt, key = f"{a} ÷ {b}", f"{a}/{b}"
            if prompt not in seen_prompts:
                seen_prompts.add(prompt)
                facts.append({
                    "key": key,
                    "prompt": prompt,
                    "answer": ans,
                    "mode": active_mode,
                    "source": "calibrated",
                })

    puzzle_bundle = get_due_puzzles(limit=puzzle_limit)
    return {
        "duration_seconds": 600,
        "math_mode": active_mode,
        "math_facts": facts[:math_limit],
        "total_struggled_facts": struggled_total,
        "puzzles": puzzle_bundle["due"],
        "due_count": puzzle_bundle["due_count"],
        "new_count": puzzle_bundle["new_count"],
        "total_tracked": puzzle_bundle["total_tracked"],
        "total_bank": puzzle_bundle["total_bank"],
    }

