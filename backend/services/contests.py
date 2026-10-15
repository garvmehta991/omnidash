from backend.core.config import settings, USER_VAULT_DIR, DATA_DIR, PROJECT_ROOT
"""
Programming Contests Aggregation Service
Queries Clist.by API v2 with direct fallbacks to Codeforces, AtCoder, and CodeChef.
Maintains thread-safe in-memory caching and periodic background updates.
"""

import os
import re
import json
import time
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Optional

logger = logging.getLogger("omnidash.contests")
IST = timezone(timedelta(hours=5, minutes=30))
CONTESTS_CACHE_FILE = os.path.join(DATA_DIR, "contests_cache.json")

contest_lock = threading.Lock()
_worker_started = False

contest_cache: Dict[str, Any] = {
    "contests": [],
    "last_updated_epoch": 0,
    "last_updated_ist": "Never",
    "source": "Initializing",
    "clist_enabled": False,
    "errors": [],
    "platform_counts": {"all": 0, "codeforces": 0, "codechef": 0, "atcoder": 0},
}


def _load_disk_contest_cache() -> Optional[Dict[str, Any]]:
    try:
        if os.path.exists(CONTESTS_CACHE_FILE):
            with open(CONTESTS_CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and data.get("contests"):
                    return data
    except Exception:
        pass
    return None


def _save_disk_contest_cache(cache_obj: Dict[str, Any]) -> None:
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(CONTESTS_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache_obj, f, indent=2)
    except Exception as e:
        logger.warning("Failed to write contests cache file: %s", e)


def format_duration(seconds: int) -> str:
    """Formats duration in seconds to human readable 'Xh Ym' or 'Xd'."""
    if seconds <= 0:
        return "Unknown"
    hrs = seconds // 3600
    mins = (seconds % 3600) // 60
    days = hrs // 24
    hrs = hrs % 24
    if days > 0:
        return f"{days}d {hrs}h" if hrs > 0 else f"{days}d"
    if hrs > 0:
        return f"{hrs}h {mins}m" if mins > 0 else f"{hrs}h"
    return f"{mins}m"


def fetch_from_codeforces() -> List[Dict[str, Any]]:
    """Queries Codeforces API for ongoing and upcoming contests."""
    url = "https://codeforces.com/api/contest.list"
    resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    if data.get("status") != "OK":
        raise ValueError(f"Codeforces API error: {data.get('comment')}")

    contests = []
    now = time.time()
    for c in data.get("result", []):
        phase = c.get("phase")
        if phase in ("BEFORE", "CODING"):
            start_epoch = int(c.get("startTimeSeconds", 0))
            duration_sec = int(c.get("durationSeconds", 0))
            if start_epoch + duration_sec <= now:
                continue
            dt_ist = datetime.fromtimestamp(start_epoch, tz=IST)
            is_ongoing = (phase == "CODING") or (start_epoch <= now < start_epoch + duration_sec)
            contest_url = (
                f"https://codeforces.com/contest/{c.get('id')}"
                if is_ongoing
                else f"https://codeforces.com/contestRegistration/{c.get('id')}"
            )
            contests.append({
                "platform": "Codeforces",
                "platform_id": "codeforces",
                "name": c.get("name", "Codeforces Round"),
                "start_epoch": start_epoch,
                "start_time_ist": dt_ist.strftime("%d %b (%a), %I:%M %p IST"),
                "duration_seconds": duration_sec,
                "duration_str": format_duration(duration_sec),
                "url": contest_url,
                "is_ongoing": is_ongoing,
            })
    return contests


def fetch_from_atcoder() -> List[Dict[str, Any]]:
    """Scrapes AtCoder active (ongoing) and upcoming contests page."""
    url = "https://atcoder.jp/contests/"
    resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
    resp.raise_for_status()
    text = resp.text

    contests = []
    now = time.time()

    for table_id in ("contest-table-action", "contest-table-upcoming"):
        match = re.search(rf'id=["\']{table_id}["\'].*?<tbody>(.*?)</tbody>', text, re.DOTALL)
        if not match:
            continue
        tbody = match.group(1)
        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", tbody, re.DOTALL)
        for row in rows:
            time_match = re.search(r"<time[^>]*>(.*?)</time>", row)
            title_match = re.search(r'<a href=["\']/contests/([^"\']+)["\']>(.*?)</a>', row)
            dur_match = re.search(r'<td class=["\']text-center["\']>(\d+):(\d{2})</td>', row)

            if time_match and title_match:
                time_str = time_match.group(1).strip()
                contest_id = title_match.group(1).strip()
                contest_name = re.sub(r"<[^>]+>", "", title_match.group(2)).strip()

                duration_sec = 0
                if dur_match:
                    hours = int(dur_match.group(1))
                    mins = int(dur_match.group(2))
                    duration_sec = hours * 3600 + mins * 60

                try:
                    dt = datetime.strptime(time_str, "%Y-%m-%d %H:%M:%S%z")
                    start_epoch = int(dt.timestamp())
                    if start_epoch + (duration_sec or 7200) <= now:
                        continue
                    dt_ist = dt.astimezone(IST)
                    start_formatted = dt_ist.strftime("%d %b (%a), %I:%M %p IST")
                except Exception:
                    continue

                contests.append({
                    "platform": "AtCoder",
                    "platform_id": "atcoder",
                    "name": contest_name,
                    "start_epoch": start_epoch,
                    "start_time_ist": start_formatted,
                    "duration_seconds": duration_sec,
                    "duration_str": format_duration(duration_sec),
                    "url": f"https://atcoder.jp/contests/{contest_id}",
                    "is_ongoing": start_epoch <= now < (start_epoch + (duration_sec or 7200)),
                })
    return contests


def fetch_from_codechef() -> List[Dict[str, Any]]:
    """Queries CodeChef API for ongoing (present) and upcoming (future) contests."""
    url = "https://www.codechef.com/api/list/contests/all?sort_by=START&sorting_order=asc&offset=0&mode=all"
    resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    present = data.get("present_contests", [])
    future = data.get("future_contests", [])

    contests = []
    now = time.time()
    seen_codes = set()
    for c in present + future:
        code = c.get("contest_code", "")
        if code and code in seen_codes:
            continue
        if code:
            seen_codes.add(code)

        start_iso = c.get("contest_start_date_iso", "")
        if not start_iso:
            continue
        dur_mins = int(c.get("contest_duration", 0))
        duration_sec = dur_mins * 60
        try:
            dt = datetime.fromisoformat(start_iso)
            start_epoch = int(dt.timestamp())
            if start_epoch + (duration_sec or 7200) <= now:
                continue
            dt_ist = dt.astimezone(IST)
            start_formatted = dt_ist.strftime("%d %b (%a), %I:%M %p IST")
        except Exception:
            continue

        contests.append({
            "platform": "CodeChef",
            "platform_id": "codechef",
            "name": c.get("contest_name", f"CodeChef {code}"),
            "start_epoch": start_epoch,
            "start_time_ist": start_formatted,
            "duration_seconds": duration_sec,
            "duration_str": format_duration(duration_sec),
            "url": f"https://www.codechef.com/{code}",
            "is_ongoing": start_epoch <= now < (start_epoch + (duration_sec or 7200)),
        })
    return contests


def refresh_contests(cfg_loader_fn=None, cf_refresher_fn=None):
    """Fetches latest contests from configured sources and updates thread-safe cache."""
    global contest_cache
    cf_handle = ""
    if cfg_loader_fn:
        try:
            cfg = cfg_loader_fn()
            cf_handle = cfg.get("cf_handle", "").strip()
        except Exception:
            pass

    all_contests: List[Dict[str, Any]] = []
    errors = []
    source_parts = []
    with ThreadPoolExecutor(max_workers=3) as executor:
        future_to_platform = {
            executor.submit(fetch_from_codeforces): "Codeforces",
            executor.submit(fetch_from_atcoder): "AtCoder",
            executor.submit(fetch_from_codechef): "CodeChef",
        }
        for future in as_completed(future_to_platform):
            platform = future_to_platform[future]
            try:
                res = future.result(timeout=10)
                if res:
                    all_contests.extend(res)
                    source_parts.append(f"{platform} ({len(res)})")
            except Exception as e:
                errors.append(f"{platform} API: {e}")

    source = "Direct APIs: " + (", ".join(source_parts) if source_parts else "None")

    all_contests.sort(key=lambda x: x["start_epoch"])
    fetched_live = len(all_contests) > 0

    # If live fetch failed, try disk cache first before offline sample
    if not all_contests:
        disk_data = _load_disk_contest_cache()
        if disk_data and disk_data.get("contests"):
            all_contests = disk_data["contests"]
            source = disk_data.get("source", "Disk Cache")

    # Fallback placeholder if completely offline
    if not all_contests and not contest_cache.get("contests"):
        now_epoch = int(time.time())
        all_contests = [
            {
                "platform": "Codeforces",
                "platform_id": "codeforces",
                "name": "Codeforces Round (Div. 2) [Offline Sample]",
                "start_epoch": now_epoch + 7200,
                "start_time_ist": (datetime.now(IST) + timedelta(hours=2)).strftime("%d %b (%a), %I:%M %p IST"),
                "duration_seconds": 7200,
                "duration_str": "2h",
                "url": "https://codeforces.com/contests",
            }
        ]
        source = "Offline Fallback Cache"

    now_ist = datetime.now(IST).strftime("%d %b, %I:%M %p IST")
    cf_cnt = sum(1 for c in all_contests if c.get("platform_id") == "codeforces")
    cc_cnt = sum(1 for c in all_contests if c.get("platform_id") == "codechef")
    ac_cnt = sum(1 for c in all_contests if c.get("platform_id") == "atcoder")
    platform_counts = {
        "all": len(all_contests),
        "codeforces": cf_cnt,
        "codechef": cc_cnt,
        "atcoder": ac_cnt,
    }

    with contest_lock:
        if all_contests:
            contest_cache["contests"] = all_contests
            contest_cache["last_updated_epoch"] = int(time.time())
            contest_cache["last_updated_ist"] = now_ist
            contest_cache["source"] = source
            contest_cache["clist_enabled"] = False
            contest_cache["errors"] = errors
            contest_cache["platform_counts"] = platform_counts
            if fetched_live:
                _save_disk_contest_cache(dict(contest_cache))

    logger.info("Contest cache updated. Total: %d, source: %s", len(all_contests), source)

    if cf_handle and cf_refresher_fn:
        try:
            cf_refresher_fn(cf_handle)
        except Exception as e:
            logger.warning("CF user stats refresh error: %s", e)


def get_contest_data() -> Dict[str, Any]:
    """Returns thread-safe snapshot of contests data and metadata with live ongoing status."""
    now = time.time()
    with contest_lock:
        if not contest_cache.get("contests") or contest_cache.get("source") in ("Initializing", "Offline Fallback Cache"):
            disk_data = _load_disk_contest_cache()
            if disk_data and disk_data.get("contests"):
                contest_cache.update(disk_data)

        raw_list = list(contest_cache["contests"])
        contests_list = []
        for c in raw_list:
            item = dict(c)
            start_ep = int(item.get("start_epoch", 0))
            dur_sec = int(item.get("duration_seconds", 0)) or 7200
            if start_ep + dur_sec <= now and len(raw_list) > 1:
                continue
            item["is_ongoing"] = start_ep <= now < (start_ep + dur_sec)
            contests_list.append(item)

        # Sort ongoing contests to the very top (soonest ending first), then upcoming (soonest starting first)
        contests_list.sort(
            key=lambda x: (
                0 if x.get("is_ongoing") else 1,
                (int(x.get("start_epoch", 0)) + int(x.get("duration_seconds", 0)))
                if x.get("is_ongoing")
                else int(x.get("start_epoch", 0)),
            )
        )

        cf_cnt = sum(1 for c in contests_list if c.get("platform_id") == "codeforces")
        cc_cnt = sum(1 for c in contests_list if c.get("platform_id") == "codechef")
        ac_cnt = sum(1 for c in contests_list if c.get("platform_id") == "atcoder")
        platform_counts = {
            "all": len(contests_list),
            "codeforces": cf_cnt,
            "codechef": cc_cnt,
            "atcoder": ac_cnt,
        }

        return {
            "contests": contests_list,
            "platform_counts": platform_counts,
            "cache_info": {
                "last_updated_ist": contest_cache["last_updated_ist"],
                "source": contest_cache["source"],
                "clist_enabled": contest_cache["clist_enabled"],
                "total_contests": len(contests_list),
            },
            "errors": list(contest_cache["errors"]),
        }


_contest_stop_event = threading.Event()


def start_contest_watcher(cfg_loader_fn, cf_refresher_fn=None, stop_event: Optional[threading.Event] = None):
    """Starts background daemon loop to refresh contests periodically."""
    global _worker_started, _contest_stop_event
    if _worker_started:
        return
    _worker_started = True
    if stop_event is not None:
        _contest_stop_event = stop_event
    else:
        _contest_stop_event.clear()

    def _worker():
        try:
            refresh_contests(cfg_loader_fn, cf_refresher_fn)
        except Exception as e:
            logger.error("Startup fetch exception: %s", e)

        while not _contest_stop_event.is_set():
            interval = 600
            try:
                cfg = cfg_loader_fn()
                interval = int(cfg.get("refresh_interval_seconds", 600))
            except Exception:
                pass
            if _contest_stop_event.wait(interval):
                break
            try:
                refresh_contests(cfg_loader_fn, cf_refresher_fn)
            except Exception as e:
                logger.error("Background refresh error: %s", e)

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()


def stop_contest_watcher():
    """Signals contests background watcher to stop and resets lifecycle state."""
    global _worker_started
    _contest_stop_event.set()
    _worker_started = False
