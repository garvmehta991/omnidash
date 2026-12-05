"""
OmniDash Typing Database Service
Manages extensible typing snippets stored in data/typing/ as JSON files.
"""

import hmac
import json
import os
import re
import time
import threading
from typing import Any, Dict, List, Optional, Tuple
from werkzeug.security import check_password_hash
from v2.backend.core.config import settings
from v2.backend.core.io import atomic_write_json, safe_read_json
from .config import load_config

CATEGORY_LABELS = {
    "biases": "Cognitive Biases",
    "complexity": "Complexity Science",
    "algebra": "Algebra",
    "data_structures": "Data Structures",
    "graphs": "Graphs",
    "dp": "Dynamic Programming",
    "strings": "Strings",
    "geometry": "Geometry & Math",
    "algorithms": "CP-Algorithms",
}

_cached_typing_snippets: List[Dict[str, Any]] = []
_last_typing_mtime: float = 0.0
_last_typing_dir: str = ""
_typing_lock = threading.Lock()


def sanitize_typing_snippet_text(text: str) -> str:
    """
    Normalizes un-typable unicode characters to standard ASCII for typing practice.
    Replaces em-dashes and en-dashes with ' - ', smart quotes with standard quotes,
    and common accented letters with unaccented equivalents.
    """
    if not text:
        return ""
    text = re.sub(r"\s*[\u2014\u2013]\s*", " - ", text)
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
    text = text.replace("Á", "A").replace("É", "E").replace("Í", "I").replace("Ó", "O").replace("Ú", "U")
    text = text.replace("å", "a").replace("ä", "a").replace("ø", "o")
    text = text.replace('?"?', '?"')
    return text


def load_typing_snippets(category: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Loads all typing snippets from JSON files in data/typing/.
    Uses in-memory caching with mtime validation to avoid repeated disk reads and JSON parsing.
    """
    global _cached_typing_snippets, _last_typing_mtime, _last_typing_dir
    typing_dir = os.path.abspath(settings.TYPING_DIR)
    os.makedirs(typing_dir, exist_ok=True)

    files = sorted(os.listdir(typing_dir))
    # Prioritize snippets.json first
    if "snippets.json" in files:
        files.remove("snippets.json")
        files.insert(0, "snippets.json")

    json_files = [f for f in files if f.endswith(".json") and f != "stats.json"]
    max_mtime = 0.0
    for f in json_files:
        try:
            m = os.path.getmtime(os.path.join(typing_dir, f))
            if m > max_mtime:
                max_mtime = m
        except OSError:
            pass

    with _typing_lock:
        if (
            _cached_typing_snippets
            and _last_typing_dir == typing_dir
            and max_mtime == _last_typing_mtime
            and max_mtime > 0
        ):
            snippets = _cached_typing_snippets
        else:
            snippets = []
            seen_ids = set()
            for fname in json_files:
                fpath = os.path.join(typing_dir, fname)
                try:
                    with open(fpath, "r", encoding="utf-8") as fh:
                        data = json.load(fh)
                    items = data if isinstance(data, list) else data.get("snippets", [])
                    for item in items:
                        if not isinstance(item, dict) or not item.get("code") or not item.get("title"):
                            continue
                        sid = str(item.get("id") or _slugify(item["title"]))
                        if sid not in seen_ids:
                            seen_ids.add(sid)
                            cat = item.get("category", "algebra")
                            snippets.append({
                                "id": sid,
                                "category": cat,
                                "categoryLabel": item.get("categoryLabel") or CATEGORY_LABELS.get(cat, cat.title()),
                                "title": sanitize_typing_snippet_text(item["title"]),
                                "code": sanitize_typing_snippet_text(item["code"]),
                            })
                except Exception:
                    continue

            _cached_typing_snippets = snippets
            _last_typing_mtime = max_mtime
            _last_typing_dir = typing_dir

    if category and category != "all":
        return [s for s in snippets if s.get("category") == category]

    return list(snippets)


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
    return slug or f"snippet_{int(time.time())}"


def verify_typing_admin_password(password: str) -> bool:
    """Checks the provided password against config.json admin_password or settings.ADMIN_PASSWORD using hash / constant-time comparison."""
    if not password:
        return False
    cfg = load_config()
    expected = cfg.get("admin_password") or settings.ADMIN_PASSWORD
    if not expected:
        return False

    if expected.startswith(("scrypt:", "pbkdf2:")):
        return check_password_hash(expected, password)

    if hasattr(settings, "ADMIN_PASSWORD_HASH") and expected == settings.ADMIN_PASSWORD:
        return check_password_hash(settings.ADMIN_PASSWORD_HASH, password)

    return hmac.compare_digest(str(password), str(expected))


def add_typing_snippet(
    title: str,
    category: str,
    code: str,
    password: str,
    snippet_id: Optional[str] = None,
    category_label: Optional[str] = None,
) -> Tuple[bool, int, Dict[str, Any]]:
    """
    Appends a new typing snippet to data/typing/snippets.json after verifying the admin password.
    Returns (success, http_status, payload).
    """
    if not verify_typing_admin_password(password):
        return False, 401, {"status": "error", "message": "Invalid admin password"}

    title_clean = sanitize_typing_snippet_text(str(title or "").strip())
    code_clean = sanitize_typing_snippet_text(str(code or "").replace("\r\n", "\n").strip("\n"))
    cat_clean = str(category or "algebra").strip().lower()

    if not title_clean or not code_clean:
        return False, 400, {"status": "error", "message": "Title and code are required"}

    if cat_clean not in CATEGORY_LABELS:
        cat_clean = "algebra"

    target_snippets_file = settings.TYPING_SNIPPETS_FILE
    v1_seed_root = os.path.abspath(str(settings.V1_SEED_DIR))
    if os.path.abspath(target_snippets_file).startswith(v1_seed_root + os.sep):
        target_snippets_file = os.path.join(settings.SEED_TYPING_DIR, "snippets.json")
    os.makedirs(os.path.dirname(target_snippets_file), exist_ok=True)
    existing: List[Dict[str, Any]] = safe_read_json(settings.TYPING_SNIPPETS_FILE, default=[])
    if not isinstance(existing, list):
        existing = []

    existing_ids = {str(s.get("id")) for s in existing if isinstance(s, dict)}
    base_id = _slugify(snippet_id or title_clean)
    final_id = base_id
    counter = 2
    while final_id in existing_ids:
        final_id = f"{base_id}_{counter}"
        counter += 1

    new_entry = {
        "id": final_id,
        "category": cat_clean,
        "title": title_clean,
        "categoryLabel": category_label or CATEGORY_LABELS.get(cat_clean, "Algebra"),
        "code": code_clean,
    }
    existing.append(new_entry)

    atomic_write_json(target_snippets_file, existing, indent=2)

    return True, 200, {
        "status": "ok",
        "snippet": new_entry,
        "total": len(existing),
    }


DEFAULT_TYPING_STATS: Dict[str, Any] = {
    "bestWpm": 0,
    "totalWpmSum": 0,
    "runs": 0,
    "totalCorrectKeys": 0,
    "totalKeysTyped": 0,
    "snippetPbs": {},
    "completedIds": [],
    "lastSnippetId": "",
    "history": [],
    "historyCleared": False,
}


def load_typing_stats() -> Dict[str, Any]:
    """Loads persistent code typing statistics from isolated file / PostgreSQL app_state_kv."""
    from v2.backend.services.db import db_get_app_state

    stats_file = settings.TYPING_STATS_FILE
    stats_dir = os.path.dirname(stats_file)
    if stats_dir:
        os.makedirs(stats_dir, exist_ok=True)
    data = safe_read_json(stats_file, default=None)
    if not isinstance(data, dict):
        try:
            pg_data = db_get_app_state("typing_stats", default=None)
            if isinstance(pg_data, dict):
                data = pg_data
        except Exception:
            data = None
    if isinstance(data, dict):
        merged = dict(DEFAULT_TYPING_STATS)
        merged.update(data)
        return merged
    return dict(DEFAULT_TYPING_STATS)


def save_typing_stats(stats: Dict[str, Any]) -> Dict[str, Any]:
    """Atomically saves typing telemetry (both aggregate and per-run payloads) to runtime JSON and PostgreSQL."""
    from v2.backend.services.db import db_set_app_state

    stats_file = settings.TYPING_STATS_FILE
    stats_dir = os.path.dirname(stats_file)
    if stats_dir:
        os.makedirs(stats_dir, exist_ok=True)
    current = load_typing_stats()
    if isinstance(stats, dict):
        if stats.get("historyCleared"):
            current = dict(DEFAULT_TYPING_STATS)
            current["historyCleared"] = True
        for k in DEFAULT_TYPING_STATS:
            if k in stats:
                current[k] = stats[k]

        # Handle per-run TypingStatsPayload submissions ({snippet_id, wpm, accuracy, time_taken_seconds, error_count})
        if "wpm" in stats and ("snippet_id" in stats or "accuracy" in stats):
            wpm_val = float(stats.get("wpm") or 0.0)
            acc_val = float(stats.get("accuracy") or 0.0)
            dur_s = float(stats.get("time_taken_seconds") or 0.0)
            err_cnt = int(stats.get("error_count") or 0)
            sid = str(stats.get("snippet_id") or "").strip()

            current["bestWpm"] = max(float(current.get("bestWpm") or 0), wpm_val)
            current["totalWpmSum"] = round(float(current.get("totalWpmSum") or 0) + wpm_val, 2)
            current["runs"] = int(current.get("runs") or 0) + 1
            current["historyCleared"] = False
            if sid:
                current["lastSnippetId"] = sid
                completed_ids = list(current.get("completedIds") or [])
                if sid not in completed_ids:
                    completed_ids.append(sid)
                current["completedIds"] = completed_ids
                pbs = dict(current.get("snippetPbs") or {})
                prev_pb = float(pbs.get(sid) or 0)
                if wpm_val > prev_pb:
                    pbs[sid] = wpm_val
                current["snippetPbs"] = pbs

            hist = list(current.get("history") or [])
            hist.append({
                "snippet_id": sid,
                "wpm": wpm_val,
                "accuracy": acc_val,
                "time_taken_seconds": dur_s,
                "error_count": err_cnt,
                "ts": int(time.time()),
            })
            current["history"] = hist[-200:]

    atomic_write_json(stats_file, current, indent=2)
    try:
        db_set_app_state("typing_stats", current)
    except Exception:
        pass
    return current


def reset_typing_stats() -> Dict[str, Any]:
    """Resets persistent code typing statistics and marks historyCleared=True."""
    from v2.backend.services.db import db_set_app_state

    reset_payload = dict(DEFAULT_TYPING_STATS)
    reset_payload["historyCleared"] = True
    stats_file = settings.TYPING_STATS_FILE
    stats_dir = os.path.dirname(stats_file)
    if stats_dir:
        os.makedirs(stats_dir, exist_ok=True)
    atomic_write_json(stats_file, reset_payload, indent=2)
    try:
        db_set_app_state("typing_stats", reset_payload)
    except Exception:
        pass
    return reset_payload


def reset_typing_stats() -> Dict[str, Any]:
    """Resets all typing statistics and history back to clean defaults."""
    cleared = dict(DEFAULT_TYPING_STATS)
    cleared["historyCleared"] = True
    return save_typing_stats(cleared)
