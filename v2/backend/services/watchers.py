"""
OmniDash Background Watchers Lifecycle Registry.
Manages background polling threads for Codeforces submissions and CP Contests.
Guarantees clean startup, shutdown, and prevents duplicate thread spawning.
"""

import logging
import threading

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

        from v2.backend.services.config import load_config
        from v2.backend.services.codeforces import start_cf_watcher, fetch_cf_user_stats
        from v2.backend.services.contests import start_contest_watcher

        start_contest_watcher(
            cfg_loader_fn=load_config,
            cf_refresher_fn=fetch_cf_user_stats,
            stop_event=_stop_event,
        )
        start_cf_watcher(
            get_handle_fn=lambda: load_config().get("cf_handle", "").strip(),
            stop_event=_stop_event,
        )

        def _digest_worker():
            while not _stop_event.is_set():
                try:
                    from v2.backend.services.digest import send_weekly_digest
                    res = send_weekly_digest(force=False)
                    if res.get("sent"):
                        logger.info("Dispatched scheduled Sunday weekly digest push notification.")
                except Exception as e:
                    logger.debug("Scheduled weekly digest check: %s", e)
                # Check every 30 minutes
                if _stop_event.wait(1800):
                    break

        digest_thread = threading.Thread(target=_digest_worker, daemon=True)
        digest_thread.start()

        def _inbox_worker():
            while not _stop_event.is_set():
                try:
                    from v2.backend.services.inbox import is_inbox_connected, sync_email_inbox
                    if is_inbox_connected():
                        ok, res = sync_email_inbox(days_back=3)
                        new_count = res.get("new", 0) if ok and isinstance(res, dict) else 0
                        if new_count > 0:
                            logger.info("Background inbox sync detected %d new candidate(s).", new_count)
                            from v2.backend.services.notify import send_notification
                            send_notification(
                                title=f"Inbox: {new_count} new event candidate(s)",
                                message="Academic/career deadlines detected from forwarded emails.",
                                category="general",
                                priority=3,
                                tags=["email", "incoming_envelope"],
                            )
                except Exception as e:
                    logger.debug("Scheduled inbox sync error: %s", e)
                # Check every 15 minutes
                if _stop_event.wait(900):
                    break

        inbox_thread = threading.Thread(target=_inbox_worker, daemon=True)
        inbox_thread.start()

        _watchers_started = True
        logger.info("Background watchers successfully started.")


def stop_watchers():
    """Signals all background daemon watchers to terminate and resets state."""
    global _watchers_started
    with _watchers_lock:
        if not _watchers_started:
            return
        _stop_event.set()

        from v2.backend.services.codeforces import stop_cf_watcher
        from v2.backend.services.contests import stop_contest_watcher

        stop_cf_watcher()
        stop_contest_watcher()
        _watchers_started = False
        logger.info("Background watchers stopped.")


def are_watchers_running() -> bool:
    """Returns True if background watchers are active."""
    return _watchers_started
