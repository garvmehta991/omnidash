"""
OmniDash Background Watchers Lifecycle Registry.
Manages background polling threads for Codeforces submissions and CP Contests.
Guarantees clean startup, shutdown, and prevents duplicate thread spawning.
"""

import logging
import threading
from typing import Optional

logger = logging.getLogger("omnidash.watchers")

_watchers_lock = threading.Lock()
_watchers_started = False
_stop_event = threading.Event()


def start_watchers():
    """Starts all background daemon watchers if not already running."""
    global _watchers_started
    with _watchers_lock:
        if _watchers_started:
            logger.debug("Background watchers already running; skipping start.")
            return
        _stop_event.clear()

        from backend.services.config import load_config
        from backend.services.codeforces import start_cf_watcher, fetch_cf_user_stats
        from backend.services.contests import start_contest_watcher

        start_contest_watcher(
            cfg_loader_fn=load_config,
            cf_refresher_fn=fetch_cf_user_stats,
            stop_event=_stop_event,
        )
        start_cf_watcher(
            get_handle_fn=lambda: load_config().get("cf_handle", "").strip(),
            stop_event=_stop_event,
        )
        _watchers_started = True
        logger.info("Background watchers successfully started.")


def stop_watchers():
    """Signals all background daemon watchers to terminate and resets state."""
    global _watchers_started
    with _watchers_lock:
        if not _watchers_started:
            return
        _stop_event.set()

        from backend.services.codeforces import stop_cf_watcher
        from backend.services.contests import stop_contest_watcher

        stop_cf_watcher()
        stop_contest_watcher()
        _watchers_started = False
        logger.info("Background watchers stopped.")


def are_watchers_running() -> bool:
    """Returns True if background watchers are active."""
    return _watchers_started
