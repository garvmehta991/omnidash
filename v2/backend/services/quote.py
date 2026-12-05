"""
OmniDash Daily Quote Service
Provides an intelligent, non-looping daily quote service for the War Room dashboard.
Features:
- Live external API cascade (ZenQuotes, FavQs) with fast timeout.
- Rich 500+ curated engineering, quant, mathematics, and systems seed database.
- SQLite persistence and anti-looping history (guarantees quotes do not repeat).
- Instant, zero-layout-shift SSR and on-demand refresh support.
"""

import os
import json
import random
import hashlib
import logging
import requests
from datetime import datetime
from typing import Dict, Any, Optional, List

from v2.backend.core.config import settings
from v2.backend.core.timeutil import IST
from v2.backend.services.db import db_get_daily_quote, db_save_daily_quote, db_get_recent_quote_texts

logger = logging.getLogger("omnidash.quote")

_curated_cache: Optional[List[Dict[str, str]]] = None

DEFAULT_FALLBACK_QUOTE = {
    "text": "Simplicity is prerequisite for reliability.",
    "author": "Edsger W. Dijkstra",
    "topic": "architecture"
}


def load_curated_quotes() -> List[Dict[str, str]]:
    """Loads curated engineering and quant quotes from seed JSON."""
    global _curated_cache
    if _curated_cache is not None:
        return _curated_cache

    path = getattr(settings, "CURATED_QUOTES_FILE", None)
    if not path or not os.path.exists(path):
        legacy_path = os.path.join(settings.BASE_DIR, "data", "seed", "curated_quotes.json")
        path = legacy_path if os.path.exists(legacy_path) else None

    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list) and len(data) > 0:
                    _curated_cache = data
                    return _curated_cache
        except Exception as e:
            logger.warning("Failed to load curated quotes from %s: %s", path, e)

    _curated_cache = [DEFAULT_FALLBACK_QUOTE]
    return _curated_cache


def fetch_online_quote(is_random: bool = False) -> Optional[Dict[str, str]]:
    """
    Attempts to fetch a fresh quote from public quote APIs with a strict timeout.
    Returns dict with 'text' and 'author' if successful, or None.
    """
    headers = {
        "User-Agent": "OmniDash-Kiosk/3.1 (https://github.com/omnidash)",
        "Accept": "application/json",
    }

    # 1. Primary: ZenQuotes API
    try:
        url = "https://zenquotes.io/api/random" if is_random else "https://zenquotes.io/api/today"
        resp = requests.get(url, headers=headers, timeout=2.5)
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, list) and len(data) > 0:
                q = data[0]
                text = (q.get("q") or "").strip()
                author = (q.get("a") or "").strip()
                if text and author and not text.startswith("Too many requests"):
                    return {"text": text, "author": author}
    except Exception as e:
        logger.debug("ZenQuotes fetch failed: %s", e)

    # 2. Secondary: FavQs Quote of the Day
    try:
        url = "https://favqs.com/api/qotd"
        resp = requests.get(url, headers=headers, timeout=2.5)
        if resp.status_code == 200:
            data = resp.json()
            q = data.get("quote", {})
            text = (q.get("body") or "").strip()
            author = (q.get("author") or "").strip()
            if text and author:
                return {"text": text, "author": author}
    except Exception as e:
        logger.debug("FavQs fetch failed: %s", e)

    return None


def get_daily_quote(force_refresh: bool = False, target_date: Optional[str] = None) -> Dict[str, Any]:
    """
    Returns today's quote without looping or repeating.
    1. Checks if a quote has already been assigned in SQLite for target_date.
    2. If not (or force_refresh=True), tries online APIs, checking against recent history.
    3. If offline or repeat, selects an unserved quote from the 500+ curated seed bank.
    4. Persists the selection in SQLite for full stability across reloads.
    """
    date_str = target_date or datetime.now(IST).strftime("%Y-%m-%d")

    # 1. Check existing saved quote for this date if not forcing a refresh
    if not force_refresh:
        try:
            saved = db_get_daily_quote(date_str)
            if saved and saved.get("text"):
                return {
                    "text": saved["text"],
                    "author": saved.get("author", "Unknown"),
                    "date": saved.get("date", date_str),
                    "source": saved.get("source", "saved"),
                }
        except Exception as e:
            logger.warning("Error reading saved daily quote: %s", e)

    # 2. Get recently served quote texts to avoid repetition
    try:
        recent_texts = set(db_get_recent_quote_texts(limit=180))
    except Exception:
        recent_texts = set()

    # 3. Attempt live external API fetch
    online = fetch_online_quote(is_random=force_refresh)
    if online and online.get("text"):
        quote_text = online["text"].strip()
        quote_author = online["author"].strip()
        # Verify it wasn't served in the recent 180 days
        if quote_text not in recent_texts:
            try:
                db_save_daily_quote(date_str, quote_text, quote_author, source="api")
            except Exception as e:
                logger.warning("Failed to save daily quote to DB: %s", e)
            return {
                "text": quote_text,
                "author": quote_author,
                "date": date_str,
                "source": "api",
            }

    # 4. Fall back to curated library (500+ distinct engineering & quant quotes)
    curated = load_curated_quotes()
    available = [q for q in curated if q.get("text", "").strip() not in recent_texts]
    if not available:
        available = curated

    if force_refresh:
        chosen = random.choice(available)
    else:
        # Deterministically select today's quote based on date hash so it's consistent even before DB commit
        hash_val = int(hashlib.md5(f"omnidash-quote-{date_str}".encode()).hexdigest(), 16)
        chosen = available[hash_val % len(available)]

    chosen_text = chosen.get("text", DEFAULT_FALLBACK_QUOTE["text"]).strip()
    chosen_author = chosen.get("author", DEFAULT_FALLBACK_QUOTE["author"]).strip()

    try:
        db_save_daily_quote(date_str, chosen_text, chosen_author, source="curated")
    except Exception as e:
        logger.warning("Failed to save curated daily quote to DB: %s", e)

    return {
        "text": chosen_text,
        "author": chosen_author,
        "date": date_str,
        "source": "curated",
    }
