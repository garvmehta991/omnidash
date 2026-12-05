"""OmniDash Push Notification Service via ntfy.

Dispatches non-blocking, fire-and-forget push alerts for:
- Deadlines due within 24 hours
- Contests starting within 1 hour
- Newly accepted Codeforces problem solves

Zero external hosted dependencies. Fully optional and no-op when unset.
"""

import logging
import queue
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Set
import requests

from v2.backend.core.config import settings
from v2.backend.core.timeutil import IST

logger = logging.getLogger("omnidash.notify")

_dedupe_lock = threading.Lock()
_notified_keys: Set[str] = set()

_notify_queue: queue.Queue = queue.Queue(maxsize=50)
_notify_worker_lock = threading.Lock()
_notify_worker_thread: Optional[threading.Thread] = None


def reset_dedupe_cache() -> None:
    """Clears in-memory deduplication set (used primarily by test suites)."""
    with _dedupe_lock:
        _notified_keys.clear()


def _notify_queue_worker():
    while True:
        try:
            item = _notify_queue.get()
            if item is None:
                break
            _dispatch_ntfy(*item)
            _notify_queue.task_done()
        except Exception as e:
            logger.debug("Error in notify queue worker: %s", e)


def _ensure_notify_worker():
    global _notify_worker_thread
    with _notify_worker_lock:
        if _notify_worker_thread is None or not _notify_worker_thread.is_alive():
            _notify_worker_thread = threading.Thread(target=_notify_queue_worker, daemon=True)
            _notify_worker_thread.start()


def is_notify_enabled(category: Optional[str] = None) -> bool:
    """Checks whether notifications are globally enabled and enabled for the given category."""
    if not settings.NOTIFY_ENABLED:
        return False
    if not settings.NTFY_TOPIC:
        return False
    if category == "deadlines" and not settings.NOTIFY_DEADLINES:
        return False
    if category == "contests" and not settings.NOTIFY_CONTESTS:
        return False
    if category == "cf_solves" and not settings.NOTIFY_CF_SOLVES:
        return False
    if category == "attendance" and not settings.NOTIFY_ATTENDANCE:
        return False
    if category == "digest" and not settings.NOTIFY_DIGEST:
        return False
    return True


def _dispatch_ntfy(
    url: str,
    topic: str,
    title: str,
    message: str,
    priority: int,
    tags: Optional[List[str]],
    click_url: Optional[str],
) -> None:
    """Worker function executed in a detached daemon thread."""
    endpoint = f"{url}/{topic}"
    headers: Dict[str, str] = {
        "Title": title,
        "Priority": str(priority),
    }
    if tags:
        headers["Tags"] = ",".join(tags)
    if click_url:
        headers["Click"] = click_url

    try:
        resp = requests.post(endpoint, data=message.encode("utf-8"), headers=headers, timeout=5)
        if resp.status_code >= 400:
            logger.debug("ntfy returned non-2xx code %d: %s", resp.status_code, resp.text)
        else:
            logger.info("Dispatched ntfy alert: '%s' to %s", title, topic)
    except Exception as e:
        logger.debug("Failed to dispatch ntfy notification (non-blocking): %s", e)


def send_notification(
    title: str,
    message: str,
    category: str = "general",
    priority: int = 3,
    tags: Optional[List[str]] = None,
    click_url: Optional[str] = None,
    dedupe_key: Optional[str] = None,
) -> bool:
    """Dispatches a push notification via ntfy using a bounded fire-and-forget queue.

    Returns True if the notification was scheduled/sent, False if skipped (disabled, deduplicated, or unset).
    """
    if not is_notify_enabled(category):
        return False

    if dedupe_key:
        with _dedupe_lock:
            if dedupe_key in _notified_keys:
                return False
            _notified_keys.add(dedupe_key)

    _ensure_notify_worker()
    item = (
        settings.NTFY_URL,
        settings.NTFY_TOPIC,
        title,
        message,
        priority,
        tags,
        click_url,
    )
    try:
        _notify_queue.put_nowait(item)
        return True
    except queue.Full:
        logger.warning("Notify queue full (50); dropping alert '%s'", title)
        return False


def notify_deadline_if_due(deadline: Dict[str, Any]) -> bool:
    """Sends a notification if an uncompleted deadline is due within 24 hours."""
    if deadline.get("completed"):
        return False

    due_str = deadline.get("due_date", "")
    if not due_str:
        return False

    # Try parsing ISO or YYYY-MM-DD
    due_dt = None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(due_str, fmt)
            due_dt = parsed.replace(tzinfo=IST)
            break
        except ValueError:
            continue

    if not due_dt:
        return False

    now = datetime.now(IST)
    diff = (due_dt - now).total_seconds()
    # Alert if due in less than 24h (and not overdue by more than 2h)
    if -7200 <= diff <= 86400:
        hours_left = max(0, int(diff // 3600))
        mins_left = max(0, int((diff % 3600) // 60))
        time_tag = f"in {hours_left}h {mins_left}m" if diff > 0 else "OVERDUE"
        dl_id = deadline.get("id") or due_str
        return send_notification(
            title=f"Deadline [{time_tag}]: {deadline.get('title', 'Task')}",
            message=f"Course: {deadline.get('course', 'General')} | Due: {due_str}",
            category="deadlines",
            priority=4,
            tags=["warning", "calendar"],
            dedupe_key=f"deadline:{dl_id}:{due_str}",
        )
    return False


def check_all_deadlines() -> int:
    """Checks all active academic deadlines and dispatches alerts for ones due <24h."""
    from v2.backend.services.config import load_deadlines

    try:
        deadlines = load_deadlines()
    except Exception as e:
        logger.debug("Could not load deadlines for notification scan: %s", e)
        return 0

    count = 0
    for d in deadlines:
        if notify_deadline_if_due(d):
            count += 1
    return count


def notify_contest_if_soon(contest: Dict[str, Any]) -> bool:
    """Sends a notification if a programming contest starts within 1 hour."""
    start_epoch = contest.get("start_epoch", 0)
    if not start_epoch:
        return False

    now = time.time()
    diff = start_epoch - now
    # If starting in less than 60 minutes and hasn't started yet
    if 0 <= diff <= 3600:
        mins_left = max(1, int(diff // 60))
        platform = contest.get("platform", "Contest")
        name = contest.get("name", "Round")
        return send_notification(
            title=f"Contest Alert (Starts in {mins_left}m): {name}",
            message=f"{platform} round scheduled for {contest.get('start_time_ist', 'soon')}. Duration: {contest.get('duration_str', 'N/A')}",
            category="contests",
            priority=4,
            tags=["trophy", "stopwatch"],
            click_url=contest.get("url"),
            dedupe_key=f"contest:{platform}:{name}:{start_epoch}",
        )
    return False


def check_contests(contests_list: List[Dict[str, Any]]) -> int:
    """Scans contest list and sends notifications for contests starting in <1h."""
    count = 0
    for c in contests_list:
        if notify_contest_if_soon(c):
            count += 1
    return count


def notify_cf_solve(solve: Dict[str, Any]) -> bool:
    """Sends a notification when an accepted Codeforces problem solve is recorded."""
    prob_id = solve.get("id")
    if not prob_id:
        return False

    name = solve.get("name", prob_id)
    rating = solve.get("rating")
    rating_str = f"Rating: {rating}" if rating else "Unrated"
    tags = solve.get("tags") or []
    tags_str = f" | Tags: {', '.join(tags[:3])}" if tags else ""

    return send_notification(
        title=f"Codeforces Solved: {name}",
        message=f"{rating_str}{tags_str} • Solved at {solve.get('time', 'recently')}",
        category="cf_solves",
        priority=3,
        tags=["white_check_mark", "chart_with_upwards_trend"],
        click_url=solve.get("url"),
        dedupe_key=f"cf_solve:{prob_id}",
    )


def check_cf_solves(recent_solves: List[Dict[str, Any]]) -> int:
    """Scans recent solves and sends alerts for new solves."""
    count = 0
    for s in recent_solves:
        if notify_cf_solve(s):
            count += 1
    return count
