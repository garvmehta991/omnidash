"""
Competitive Programming & Developer Profiles Service
Handles Codeforces profile stats, daily problem streaks, rating history,
LeetCode GraphQL metrics, GitHub public contributions, and background polling.
"""

from v2.backend.core.config import settings
import os
import time
import math
import logging
import threading
import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
import urllib.parse

from v2.backend.core.timeutil import IST
from v2.backend.core.io import atomic_write_json, safe_read_json
from v2.backend.core.cache import TTLCache

logger = logging.getLogger("omnidash.cp")

cf_lock = threading.Lock()
_cf_worker_started = False
_cf_stop_event = threading.Event()

_lc_fetch_cache = TTLCache(default_ttl=300.0)
_gh_fetch_cache = TTLCache(default_ttl=300.0)

_cf_session: Optional[requests.Session] = None
_last_sub_id: Optional[int] = None
_all_subs: List[Dict[str, Any]] = []
_last_fetched_handle: str = ""


def get_cf_session() -> requests.Session:
    """Returns a reusable requests.Session with connection pooling and retry/backoff."""
    global _cf_session
    if _cf_session is None:
        s = requests.Session()
        retries = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retries)
        s.mount("https://", adapter)
        s.mount("http://", adapter)
        _cf_session = s
    return _cf_session


def load_cf_cache() -> Dict[str, Any]:
    """Loads Codeforces profile cache from disk."""
    default_cf = {
        "handle": "",
        "rating": 0,
        "max_rating": 0,
        "rank": "Unrated",
        "solved_today": 0,
        "target_today": 3,
        "streak_days": 0,
        "total_solved": 102,
        "level": 16,
        "xp_current": 3454,
        "xp_target": 12800,
        "profile_web_stats": {
            "all_time": 102,
            "last_year": 102,
            "last_month": 1,
            "max_streak": 5,
        },
        "baseline_api_solved": 87,
        "api_solved_count": 87,
        "last_updated_ist": "Never",
        "last_updated_epoch": 0,
        "today_date": "",
        "recent_solves": [],
        "weekly_activity": [],
        "rating_history": [],
        "contests_count": 0,
        "rating_distribution": [
            {"rating": 800, "count": 52},
            {"rating": 900, "count": 10},
            {"rating": 1000, "count": 11},
            {"rating": 1100, "count": 4},
            {"rating": 1200, "count": 6},
            {"rating": 1300, "count": 3},
            {"rating": 1400, "count": 1}
        ],
        "tag_distribution": [
            {"tag": "math", "count": 53},
            {"tag": "greedy", "count": 28},
            {"tag": "implementation", "count": 24},
            {"tag": "brute force", "count": 20},
            {"tag": "constructive algorithms", "count": 16},
            {"tag": "sortings", "count": 12},
            {"tag": "number theory", "count": 10},
            {"tag": "strings", "count": 5}
        ],
        "hardest_solved": 1400,
        "error": None,
    }
    saved = None
    try:
        from v2.backend.services.db import db_get_app_state, db_set_app_state

        pg_saved = db_get_app_state("cf_cache", default=None)
        if isinstance(pg_saved, dict):
            saved = pg_saved
    except Exception:
        saved = None

    if not isinstance(saved, dict):
        disk_saved = safe_read_json(settings.CF_CACHE_FILE, default=None)
        if isinstance(disk_saved, dict):
            saved = disk_saved
            try:
                from v2.backend.services.db import db_set_app_state

                db_set_app_state("cf_cache", saved)
            except Exception:
                pass

    if isinstance(saved, dict):
        default_cf.update(saved)
        global _last_sub_id
        if saved.get("last_sub_id"):
            _last_sub_id = saved.get("last_sub_id")
    return default_cf


def save_cf_cache(data: Dict[str, Any]):
    """Persists Codeforces cache authoritatively to PostgreSQL app_state_kv."""
    try:
        from v2.backend.services.db import db_set_app_state

        db_set_app_state("cf_cache", data)
    except Exception as exc:
        logger.error("Failed to save cf_cache to PostgreSQL: %s", exc)


cf_cache: Dict[str, Any] = load_cf_cache()


def _external_sync_disabled() -> bool:
    return bool(
        os.environ.get("PYTEST_CURRENT_TEST")
        or os.environ.get("OMNIDASH_DISABLE_WATCHERS", "").lower() in ("1", "true", "yes")
    )


def get_cf_stats() -> Dict[str, Any]:
    """Returns thread-safe snapshot of Codeforces statistics from PostgreSQL app_state_kv."""
    global cf_cache
    with cf_lock:
        try:
            cf_cache = load_cf_cache()
        except Exception:
            pass
        return dict(cf_cache)


def fetch_cf_user_stats(handle: str, force_profile_scrape: bool = False):
    """Fetches Codeforces profile stats, solves today, daily streaks, and gamification level."""
    global cf_cache, _last_sub_id, _all_subs, _last_fetched_handle
    if not handle:
        with cf_lock:
            cf_cache["handle"] = ""
            cf_cache["error"] = "No handle configured"
        return

    logger.info("Fetching Codeforces user stats for: %s", handle)
    safe_handle = urllib.parse.quote(handle.strip(), safe="")
    session = get_cf_session()
    try:
        # 1. User profile
        url_info = f"https://codeforces.com/api/user.info?handles={safe_handle}"
        r_info = session.get(url_info, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        r_info.raise_for_status()
        d_info = r_info.json()
        if d_info.get("status") != "OK" or not d_info.get("result"):
            raise ValueError("Handle not found on Codeforces")
        user = d_info["result"][0]
        rating = user.get("rating", 0)
        max_rating = user.get("maxRating", 0)
        rank = user.get("rank", "Unrated").title()

        # 2. Submissions & Solved Streak (Incremental fetch with fallback to full)
        is_same_handle = (_last_fetched_handle == handle)
        can_incremental = is_same_handle and (_last_sub_id is not None) and bool(_all_subs) and not force_profile_scrape

        if can_incremental:
            url_status = f"https://codeforces.com/api/user.status?handle={safe_handle}&from=1&count=50"
            r_status = session.get(url_status, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            r_status.raise_for_status()
            d_status = r_status.json()
            new_subs = d_status.get("result", [])
            sub_ids = [s.get("id") for s in new_subs]
            if _last_sub_id in sub_ids:
                idx = sub_ids.index(_last_sub_id)
                if idx > 0:
                    _all_subs = new_subs[:idx] + _all_subs
                    _last_sub_id = new_subs[0].get("id")
            else:
                # Discontinuity/cache gap: fall back to full query
                url_status = f"https://codeforces.com/api/user.status?handle={safe_handle}&from=1&count=10000"
                r_status = session.get(url_status, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
                r_status.raise_for_status()
                d_status = r_status.json()
                _all_subs = d_status.get("result", [])
                _last_sub_id = _all_subs[0].get("id") if _all_subs else None
        else:
            url_status = f"https://codeforces.com/api/user.status?handle={safe_handle}&from=1&count=10000"
            r_status = session.get(url_status, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            r_status.raise_for_status()
            d_status = r_status.json()
            _all_subs = d_status.get("result", [])
            _last_sub_id = _all_subs[0].get("id") if _all_subs else None
            _last_fetched_handle = handle

        solved_problem_ids = set()
        solved_days = set()
        daily_solve_counts: Dict[str, int] = {}
        today_solved_count = 0
        recent_solves: List[Dict[str, Any]] = []
        rating_counts: Dict[str, int] = {}
        tag_counts: Dict[str, int] = {}

        today_ist_str = datetime.now(IST).strftime("%Y-%m-%d")

        for sub in _all_subs:
            verdict = sub.get("verdict")
            if verdict in ["OK", "PRELIMINARY_PASSED"]:
                prob = sub.get("problem", {})
                c_id = prob.get("contestId") or prob.get("problemsetName") or "misc"
                p_idx = prob.get("index") or prob.get("name") or str(sub.get("id"))
                prob_id = f"{c_id}_{p_idx}"
                prob_name = prob.get("name", prob_id)

                creation_time = sub.get("creationTimeSeconds", 0)
                sub_dt_ist = datetime.fromtimestamp(creation_time, tz=IST)
                sub_date_str = sub_dt_ist.strftime("%Y-%m-%d")

                solved_days.add(sub_date_str)
                daily_solve_counts[sub_date_str] = daily_solve_counts.get(sub_date_str, 0) + 1

                if prob_id not in solved_problem_ids:
                    solved_problem_ids.add(prob_id)
                    r_val = prob.get("rating")
                    if r_val:
                        rating_counts[r_val] = rating_counts.get(r_val, 0) + 1
                    for tag in prob.get("tags", []):
                        tag_counts[tag] = tag_counts.get(tag, 0) + 1

                    if sub_date_str == today_ist_str:
                        today_solved_count += 1
                    if len(recent_solves) < 10:
                        if str(c_id).isdigit():
                            prob_url = f"https://codeforces.com/contest/{c_id}/problem/{p_idx}"
                        else:
                            prob_url = f"https://codeforces.com/problemset/problem/{c_id}/{p_idx}"
                        recent_solves.append({
                            "id": prob_id,
                            "name": prob_name,
                            "rating": prob.get("rating"),
                            "tags": prob.get("tags", [])[:3],
                            "time": sub_dt_ist.strftime("%d %b, %I:%M %p"),
                            "contestId": c_id,
                            "index": p_idx,
                            "url": prob_url
                        })

        # Calculate streak (consecutive days with at least 1 AC)
        streak = 0
        check_date = datetime.now(IST).date()
        if today_ist_str not in solved_days:
            check_date -= timedelta(days=1)

        while True:
            date_str = check_date.strftime("%Y-%m-%d")
            if date_str in solved_days:
                streak += 1
                check_date -= timedelta(days=1)
            else:
                break

        # 7-Day Consistency Activity Heatmap
        today_date = datetime.now(IST).date()
        weekly_activity = []
        for i in range(6, -1, -1):
            d = today_date - timedelta(days=i)
            d_str = d.strftime("%Y-%m-%d")
            count = daily_solve_counts.get(d_str, 0)
            weekly_activity.append({
                "date": d_str,
                "day_name": d.strftime("%a"),
                "short_date": d.strftime("%d %b"),
                "count": count,
                "target_met": count >= 3,
                "is_today": (i == 0)
            })

        rating_distribution = [
            {"rating": r, "count": c}
            for r, c in sorted(rating_counts.items())
        ]
        hardest_solved = max(rating_counts.keys()) if rating_counts else 0
        tag_distribution = [
            {"tag": t, "count": c}
            for t, c in sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)[:10]
        ]

        # 3. Contest History & Rating Trajectory
        rating_history = []
        contests_count = 0
        try:
            url_rating = f"https://codeforces.com/api/user.rating?handle={safe_handle}"
            r_rating = session.get(url_rating, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            if r_rating.status_code == 200:
                d_rating = r_rating.json()
                if d_rating.get("status") == "OK":
                    contests = d_rating.get("result", [])
                    contests_count = len(contests)
                    for c in reversed(contests[-6:]):
                        diff = c.get("newRating", 0) - c.get("oldRating", 0)
                        rating_history.append({
                            "contest_id": c.get("contestId"),
                            "contest_name": c.get("contestName"),
                            "rank": c.get("rank"),
                            "old_rating": c.get("oldRating"),
                            "new_rating": c.get("newRating"),
                            "diff": diff,
                            "diff_str": f"+{diff}" if diff > 0 else str(diff)
                        })
        except Exception as e_rating:
            logger.warning("Could not fetch CF rating history: %s", e_rating)

        total_solved = len(solved_problem_ids)
        api_solved = total_solved

        cached_profile_stats = cf_cache.get("profile_web_stats", {})
        cached_all_time = cached_profile_stats.get("all_time")
        now_epoch = int(time.time())

        if cached_all_time is not None:
            baseline = cf_cache.get("baseline_api_solved", api_solved)
            delta = max(0, api_solved - baseline)
            total_solved = cached_all_time + delta
        else:
            total_solved = api_solved

        level = 1 + int(math.sqrt(total_solved) * 1.5)
        xp_target = (level ** 2) * 50
        xp_current = total_solved * 25 + rating

        now_ist_str = datetime.now(IST).strftime("%d %b, %I:%M %p IST")

        with cf_lock:
            cf_cache.update({
                "handle": handle,
                "rating": rating,
                "max_rating": max_rating,
                "rank": rank,
                "solved_today": today_solved_count,
                "target_today": 3,
                "streak_days": streak,
                "total_solved": total_solved,
                "api_solved_count": api_solved,
                "profile_web_stats": cached_profile_stats,
                "level": level,
                "xp_current": xp_current,
                "xp_target": xp_target,
                "last_updated_ist": now_ist_str,
                "last_updated_epoch": now_epoch,
                "today_date": today_ist_str,
                "recent_solves": recent_solves,
                "weekly_activity": weekly_activity,
                "rating_history": rating_history,
                "contests_count": contests_count,
                "rating_distribution": rating_distribution,
                "tag_distribution": tag_distribution,
                "hardest_solved": hardest_solved,
                "last_sub_id": _last_sub_id,
                "error": None,
            })
            save_cf_cache(cf_cache)

        try:
            from v2.backend.services.notify import check_cf_solves
            check_cf_solves(recent_solves)
        except Exception as notify_err:
            logger.debug("CF solve notification hook failed: %s", notify_err)

        logger.info("CF stats updated for %s: %d rating, %d streak, %d solved today, %d total solved", handle, rating, streak, today_solved_count, total_solved)
    except Exception as e:
        logger.warning("Error fetching CF user stats: %s", e)
        with cf_lock:
            cf_cache["error"] = str(e)


_lc_lock = threading.Lock()
_lc_fetching = False
_last_lc_fetch_time: Dict[str, float] = {}

_gh_lock = threading.Lock()
_gh_fetching = False
_last_gh_fetch_time: Dict[str, float] = {}


def load_leetcode_cache(username: Optional[str] = None) -> Dict[str, Any]:
    """Loads LeetCode profile cache from disk with thread deduplication."""
    default_lc = {
        "username": username or "garv-iitr",
        "ranking": 5000001,
        "total_solved": 3 if (username or "") == "garv-iitr" else 0,
        "total_questions": 4059,
        "easy_solved": 2 if (username or "") == "garv-iitr" else 0,
        "easy_total": 966,
        "medium_solved": 1 if (username or "") == "garv-iitr" else 0,
        "medium_total": 2117,
        "hard_solved": 0,
        "hard_total": 976,
        "acceptance_rate": 0.0,
        "last_updated": "Never"
    }
    should_fetch = False
    saved = None
    try:
        from v2.backend.services.db import db_get_app_state, db_set_app_state

        pg_saved = db_get_app_state("leetcode_cache", default=None)
        if isinstance(pg_saved, dict):
            saved = pg_saved
    except Exception:
        saved = None

    if not isinstance(saved, dict):
        disk_saved = safe_read_json(settings.LEETCODE_CACHE_FILE, default=None)
        if isinstance(disk_saved, dict):
            saved = disk_saved
            try:
                from v2.backend.services.db import db_set_app_state

                db_set_app_state("leetcode_cache", saved)
            except Exception:
                pass
    if isinstance(saved, dict):
        saved_handle = str(saved.get("username") or saved.get("handle") or "").strip().lower()
        target_handle = (username or "").strip().lower()
        if (
            not username
            or saved_handle == target_handle
            or saved_handle.replace("-", "_") == target_handle.replace("-", "_")
            or _external_sync_disabled()
        ):
            default_lc.update(saved)
        else:
            should_fetch = True
    elif username:
        should_fetch = True

    if should_fetch and username and not _external_sync_disabled():
        with _lc_lock:
            if not _lc_fetching and not _lc_fetch_cache.is_valid(username):
                _lc_fetch_cache.set(username, True)
                threading.Thread(target=fetch_leetcode_stats, args=(username,), daemon=True).start()

    return default_lc


def save_leetcode_cache(data: Dict[str, Any]):
    """Persists LeetCode profile cache authoritatively to PostgreSQL app_state_kv."""
    try:
        from v2.backend.services.db import db_set_app_state

        db_set_app_state("leetcode_cache", data)
    except Exception as exc:
        logger.error("Failed to save leetcode_cache to PostgreSQL: %s", exc)


def fetch_leetcode_stats(username: str) -> Dict[str, Any]:
    """Queries LeetCode official GraphQL endpoint for user problem metrics."""
    global _lc_fetching
    if not username:
        return load_leetcode_cache()

    with _lc_lock:
        if _lc_fetching:
            return load_leetcode_cache(username)
        _lc_fetching = True
        _lc_fetch_cache.set(username, True)

    try:
        url = "https://leetcode.com/graphql"
        query = """
        query userProfile($username: String!) {
          allQuestionsCount { difficulty count }
          matchedUser(username: $username) {
            username
            profile { ranking reputation }
            submitStatsGlobal {
              acSubmissionNum { difficulty count submissions }
            }
          }
        }
        """
        r = requests.post(url, json={"query": query, "variables": {"username": username}}, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
        if r.status_code == 200:
            data = r.json()
            matched = data.get("data", {}).get("matchedUser")
            if matched:
                totals = {item["difficulty"]: item["count"] for item in data.get("data", {}).get("allQuestionsCount", [])}
                user_counts = {item["difficulty"]: item["count"] for item in matched.get("submitStatsGlobal", {}).get("acSubmissionNum", [])}
                res = {
                    "username": username,
                    "ranking": matched.get("profile", {}).get("ranking", 0),
                    "total_solved": user_counts.get("All", 0),
                    "total_questions": totals.get("All", 4059),
                    "easy_solved": user_counts.get("Easy", 0),
                    "easy_total": totals.get("Easy", 966),
                    "medium_solved": user_counts.get("Medium", 0),
                    "medium_total": totals.get("Medium", 2117),
                    "hard_solved": user_counts.get("Hard", 0),
                    "hard_total": totals.get("Hard", 976),
                    "acceptance_rate": 0.0,
                    "last_updated": datetime.now(IST).strftime("%d %b, %I:%M %p IST")
                }
                save_leetcode_cache(res)
                return res
    except Exception as e:
        logger.warning("Could not fetch LeetCode stats for %s: %s", username, e)
    finally:
        with _lc_lock:
            _lc_fetching = False

    return load_leetcode_cache(username)


def load_github_cache(username: Optional[str] = None) -> Dict[str, Any]:
    """Loads GitHub profile cache from disk with thread deduplication."""
    default_gh = {
        "username": username or "garvmehta991",
        "public_repos": 4,
        "followers": 3,
        "top_languages": ["C++", "Python"],
        "recent_repos": [
            {"name": "Concurso", "description": "My Competitive Programming Journey", "stars": 1, "language": "C++", "url": "https://github.com/garvmehta991/Concurso"},
            {"name": "TMI25", "description": "Python Utilities & Projects", "stars": 0, "language": "Python", "url": "https://github.com/garvmehta991/TMI25"},
            {"name": "Arvia", "description": "System Project", "stars": 0, "language": None, "url": "https://github.com/garvmehta991/Arvia"},
            {"name": "kk_lang", "description": "Custom Interpreted Language", "stars": 0, "language": None, "url": "https://github.com/garvmehta991/kk_lang"}
        ],
        "last_updated": "Never"
    }
    should_fetch = False
    saved = None
    try:
        from v2.backend.services.db import db_get_app_state, db_set_app_state

        pg_saved = db_get_app_state("github_cache", default=None)
        if isinstance(pg_saved, dict):
            saved = pg_saved
    except Exception:
        saved = None

    if not isinstance(saved, dict):
        disk_saved = safe_read_json(settings.GITHUB_CACHE_FILE, default=None)
        if isinstance(disk_saved, dict):
            saved = disk_saved
            try:
                from v2.backend.services.db import db_set_app_state

                db_set_app_state("github_cache", saved)
            except Exception:
                pass
    if isinstance(saved, dict):
        saved_handle = str(saved.get("username") or saved.get("handle") or "").strip().lower()
        target_handle = (username or "").strip().lower()
        if (
            not username
            or saved_handle == target_handle
            or saved_handle.replace("-", "_") == target_handle.replace("-", "_")
            or _external_sync_disabled()
        ):
            default_gh.update(saved)
        else:
            should_fetch = True
    elif username:
        should_fetch = True

    if should_fetch and username and not _external_sync_disabled():
        with _gh_lock:
            if not _gh_fetching and not _gh_fetch_cache.is_valid(username):
                _gh_fetch_cache.set(username, True)
                threading.Thread(target=fetch_github_stats, args=(username,), daemon=True).start()

    return default_gh


def save_github_cache(data: Dict[str, Any]):
    """Persists GitHub profile cache authoritatively to PostgreSQL app_state_kv."""
    try:
        from v2.backend.services.db import db_set_app_state

        db_set_app_state("github_cache", data)
    except Exception as exc:
        logger.error("Failed to save github_cache to PostgreSQL: %s", exc)


def fetch_github_stats(username: str) -> Dict[str, Any]:
    """Fetches public repositories and stars from GitHub REST API."""
    global _gh_fetching
    if not username:
        return load_github_cache()

    with _gh_lock:
        if _gh_fetching:
            return load_github_cache(username)
        _gh_fetching = True
        _gh_fetch_cache.set(username, True)

    try:
        safe_gh = urllib.parse.quote(username.strip(), safe="")
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(f"https://api.github.com/users/{safe_gh}", headers=headers, timeout=6)
        if r.status_code == 200:
            d = r.json()
            repos_res = requests.get(f"https://api.github.com/users/{safe_gh}/repos?per_page=6&sort=updated", headers=headers, timeout=6)
            repos: List[Dict[str, Any]] = []
            top_langs: Dict[str, int] = {}
            if repos_res.status_code == 200:
                for rp in repos_res.json():
                    lang = rp.get("language")
                    if lang:
                        top_langs[lang] = top_langs.get(lang, 0) + 1
                    repos.append({
                        "name": rp.get("name"),
                        "description": rp.get("description"),
                        "stars": rp.get("stargazers_count", 0),
                        "language": lang,
                        "url": rp.get("html_url")
                    })
            res = {
                "username": username,
                "public_repos": d.get("public_repos", 0),
                "followers": d.get("followers", 0),
                "top_languages": list(top_langs.keys())[:3] or ["C++", "Python"],
                "recent_repos": repos[:4],
                "last_updated": datetime.now(IST).strftime("%d %b, %I:%M %p IST")
            }
            save_github_cache(res)
            return res
    except Exception as e:
        logger.warning("Could not fetch GitHub stats for %s: %s", username, e)
    finally:
        with _gh_lock:
            _gh_fetching = False

    return load_github_cache(username)


def start_cf_watcher(get_handle_fn, stop_event: Optional[threading.Event] = None):
    """Starts background polling daemon for Codeforces submissions."""
    global _cf_worker_started, _cf_stop_event
    if _cf_worker_started:
        return
    _cf_worker_started = True
    if stop_event is not None:
        _cf_stop_event = stop_event
    else:
        _cf_stop_event.clear()

    def _worker():
        logger.info("Codeforces live submission background watcher started (interval: 300s)")
        if _cf_stop_event.wait(5):
            return
        while not _cf_stop_event.is_set():
            try:
                handle = get_handle_fn()
                if handle:
                    fetch_cf_user_stats(handle)
            except Exception as e:
                logger.debug("Background CF poll error: %s", e)
            if _cf_stop_event.wait(300):
                break

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()


def stop_cf_watcher():
    """Signals Codeforces background watcher to stop and resets lifecycle state."""
    global _cf_worker_started
    _cf_stop_event.set()
    _cf_worker_started = False
