"""
OmniDash Server-Sent Events (SSE) Stream Endpoint.
Broadcasts live vitals, cf-stats, contests, and ritual status on change,
with keepalive comments every 15s.
Protected with bounded concurrency, socket disconnect detection, and coalesced polling.
"""

import json
import logging
import os
import select
import socket
import threading
import time
from typing import Dict, Any, Optional
from flask import Blueprint, Response, request
from backend.services import (
    get_system_vitals,
    get_cf_stats,
    get_contest_data,
    db_get_ritual_status,
    get_timer_summary,
)

logger = logging.getLogger(__name__)
stream_bp = Blueprint("stream", __name__)

MAX_SSE_CLIENTS = int(os.environ.get("MAX_SSE_CLIENTS", 4))
_clients_lock = threading.Lock()
_active_clients = 0

_stream_condition = threading.Condition()
_cache_lock = threading.Lock()
_cached_snapshot: Dict[str, Any] = {
    "vitals": None,
    "cf": None,
    "contests": None,
    "ritual": None,
    "timer": None,
    "timestamp": 0.0,
}


def notify_stream_change() -> None:
    """Notifies all active SSE streams of a state change and invalidates the snapshot cache."""
    with _cache_lock:
        _cached_snapshot["timestamp"] = 0.0
    with _stream_condition:
        _stream_condition.notify_all()


def _get_snapshot(max_age: float = 2.0) -> Dict[str, Any]:
    """Returns a coalesced snapshot of dashboard vitals, querying at most once every max_age seconds."""
    now = time.time()
    with _cache_lock:
        if now - _cached_snapshot["timestamp"] >= max_age or _cached_snapshot["vitals"] is None:
            try:
                _cached_snapshot["vitals"] = get_system_vitals()
            except Exception as e:
                logger.warning("Error fetching vitals for SSE: %s", e)
                if _cached_snapshot["vitals"] is None:
                    _cached_snapshot["vitals"] = {}

            try:
                _cached_snapshot["cf"] = get_cf_stats()
            except Exception as e:
                logger.warning("Error fetching cf_stats for SSE: %s", e)
                if _cached_snapshot["cf"] is None:
                    _cached_snapshot["cf"] = {}

            try:
                _cached_snapshot["contests"] = get_contest_data()
            except Exception as e:
                logger.warning("Error fetching contest_data for SSE: %s", e)
                if _cached_snapshot["contests"] is None:
                    _cached_snapshot["contests"] = {}

            try:
                _cached_snapshot["ritual"] = db_get_ritual_status()
            except Exception as e:
                logger.warning("Error fetching ritual status for SSE: %s", e)
                if _cached_snapshot["ritual"] is None:
                    _cached_snapshot["ritual"] = {}

            try:
                _cached_snapshot["timer"] = get_timer_summary("365d")
            except Exception as e:
                logger.warning("Error fetching timer summary for SSE: %s", e)
                if _cached_snapshot["timer"] is None:
                    _cached_snapshot["timer"] = {}

            _cached_snapshot["timestamp"] = now

        return {
            "vitals": _cached_snapshot["vitals"],
            "cf": _cached_snapshot["cf"],
            "contests": _cached_snapshot["contests"],
            "ritual": _cached_snapshot["ritual"],
            "timer": _cached_snapshot["timer"],
        }


def _is_client_disconnected(environ: Optional[dict]) -> bool:
    """Checks whether the client TCP socket has been closed by polling for EOF without reading data."""
    if not environ:
        return False
    try:
        sock = environ.get("gunicorn.socket")
        if sock is not None:
            r, _, _ = select.select([sock], [], [], 0)
            if r:
                buf = sock.recv(1, socket.MSG_PEEK)
                if not buf:
                    return True
    except Exception:
        return True
    return False


def _format_sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


@stream_bp.route("/stream")
def sse_stream():
    once = request.args.get("once", "").lower() in ["1", "true"]
    global _active_clients

    if not once:
        with _clients_lock:
            if _active_clients >= MAX_SSE_CLIENTS:
                logger.warning(
                    "SSE client limit reached (%d/%d). Returning 503.",
                    _active_clients,
                    MAX_SSE_CLIENTS,
                )
                return Response(
                    json.dumps({
                        "error": "SSE connection pool full",
                        "message": f"Maximum concurrent SSE streams ({MAX_SSE_CLIENTS}) reached. Please retry later.",
                        "limit": MAX_SSE_CLIENTS,
                    }),
                    status=503,
                    mimetype="application/json",
                    headers={
                        "Retry-After": "5",
                        "Content-Type": "application/json",
                    },
                )
            _active_clients += 1

    environ = request.environ
    cleaned_up = False

    def _release_client():
        nonlocal cleaned_up
        if not once:
            with _clients_lock:
                if not cleaned_up:
                    cleaned_up = True
                    global _active_clients
                    _active_clients = max(0, _active_clients - 1)

    def event_generator():
        last_vitals_hash = None
        last_cf_epoch = None
        last_contest_updated = None
        last_ritual_hash = None
        last_timer_hash = None
        last_keepalive = time.time()

        try:
            # 1. Immediate initial push
            snap = _get_snapshot(max_age=0.0)

            vitals = snap["vitals"]
            yield _format_sse("vitals", vitals)
            last_vitals_hash = (vitals.get("cpu_percent"), vitals.get("uptime"))

            cf_stats = snap["cf"]
            yield _format_sse("cfstats", cf_stats)
            last_cf_epoch = cf_stats.get("last_updated_epoch")

            contest_data = snap["contests"]
            yield _format_sse("contests", contest_data)
            last_contest_updated = contest_data.get("cache_info", {}).get("last_updated_ist")

            ritual_data = snap["ritual"]
            yield _format_sse("ritual", ritual_data)
            last_ritual_hash = (
                ritual_data.get("streak"),
                ritual_data.get("count"),
                ritual_data.get("completed"),
            )

            timer_summary = snap["timer"]
            yield _format_sse("timersummary", timer_summary)
            last_timer_hash = (timer_summary.get("total_sessions"), timer_summary.get("total_minutes"))

            if once:
                return

            # 2. Main loop: push on change + 15s keepalive
            while True:
                if _is_client_disconnected(environ):
                    logger.info("SSE client disconnected (socket closed).")
                    break

                now = time.time()
                cur_snap = _get_snapshot(max_age=2.0)

                # Vitals check
                cur_vitals = cur_snap["vitals"]
                v_hash = (cur_vitals.get("cpu_percent"), cur_vitals.get("uptime"))
                if v_hash != last_vitals_hash:
                    last_vitals_hash = v_hash
                    yield _format_sse("vitals", cur_vitals)

                # CF stats check
                cur_cf = cur_snap["cf"]
                cf_epoch = cur_cf.get("last_updated_epoch")
                if cf_epoch != last_cf_epoch:
                    last_cf_epoch = cf_epoch
                    yield _format_sse("cfstats", cur_cf)

                # Contests check
                cur_contests = cur_snap["contests"]
                contest_upd = cur_contests.get("cache_info", {}).get("last_updated_ist")
                if contest_upd != last_contest_updated:
                    last_contest_updated = contest_upd
                    yield _format_sse("contests", cur_contests)

                # Ritual check
                cur_ritual = cur_snap["ritual"]
                r_hash = (
                    cur_ritual.get("streak"),
                    cur_ritual.get("count"),
                    cur_ritual.get("completed"),
                )
                if r_hash != last_ritual_hash:
                    last_ritual_hash = r_hash
                    yield _format_sse("ritual", cur_ritual)

                # Timer summary check
                cur_timer = cur_snap["timer"]
                t_hash = (cur_timer.get("total_sessions"), cur_timer.get("total_minutes"))
                if t_hash != last_timer_hash:
                    last_timer_hash = t_hash
                    yield _format_sse("timersummary", cur_timer)

                # Keepalive comment every 15s
                if now - last_keepalive >= 15:
                    last_keepalive = now
                    yield ": keepalive\n\n"

                with _stream_condition:
                    _stream_condition.wait(timeout=2.0)

        except (GeneratorExit, BrokenPipeError, ConnectionResetError):
            logger.info("SSE client disconnected.")
        except Exception as e:
            logger.error("SSE stream error: %s", e)
        finally:
            _release_client()

    resp = Response(
        event_generator(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
    if not once:
        resp.call_on_close(_release_client)
    return resp

