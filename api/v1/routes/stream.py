"""
OmniDash Server-Sent Events (SSE) Stream Endpoint.
Broadcasts live vitals, cf-stats, contests, and ritual status on change,
with keepalive comments every 15s.
"""

import json
import logging
import time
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


def _format_sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


@stream_bp.route("/stream")
def sse_stream():
    once = request.args.get("once", "").lower() in ["1", "true"]

    def event_generator():
        last_vitals_hash = None
        last_cf_epoch = None
        last_contest_updated = None
        last_ritual_hash = None
        last_timer_hash = None
        last_keepalive = time.time()

        try:
            # 1. Immediate initial push
            vitals = get_system_vitals()
            yield _format_sse("vitals", vitals)
            last_vitals_hash = (vitals.get("cpu_percent"), vitals.get("uptime"))

            cf_stats = get_cf_stats()
            yield _format_sse("cfstats", cf_stats)
            last_cf_epoch = cf_stats.get("last_updated_epoch")

            contest_data = get_contest_data()
            yield _format_sse("contests", contest_data)
            last_contest_updated = contest_data.get("cache_info", {}).get("last_updated_ist")

            ritual_data = db_get_ritual_status()
            yield _format_sse("ritual", ritual_data)
            last_ritual_hash = (
                ritual_data.get("streak"),
                ritual_data.get("count"),
                ritual_data.get("completed"),
            )

            timer_summary = get_timer_summary("365d")
            yield _format_sse("timersummary", timer_summary)
            last_timer_hash = (timer_summary.get("total_sessions"), timer_summary.get("total_minutes"))

            if once:
                return

            # 2. Main loop pushing on change + 15s keepalive
            while True:
                now = time.time()

                # Vitals check
                cur_vitals = get_system_vitals()
                v_hash = (cur_vitals.get("cpu_percent"), cur_vitals.get("uptime"))
                if v_hash != last_vitals_hash:
                    last_vitals_hash = v_hash
                    yield _format_sse("vitals", cur_vitals)

                # CF stats check
                cur_cf = get_cf_stats()
                cf_epoch = cur_cf.get("last_updated_epoch")
                if cf_epoch != last_cf_epoch:
                    last_cf_epoch = cf_epoch
                    yield _format_sse("cfstats", cur_cf)

                # Contests check
                cur_contests = get_contest_data()
                contest_upd = cur_contests.get("cache_info", {}).get("last_updated_ist")
                if contest_upd != last_contest_updated:
                    last_contest_updated = contest_upd
                    yield _format_sse("contests", cur_contests)

                # Ritual check
                cur_ritual = db_get_ritual_status()
                r_hash = (
                    cur_ritual.get("streak"),
                    cur_ritual.get("count"),
                    cur_ritual.get("completed"),
                )
                if r_hash != last_ritual_hash:
                    last_ritual_hash = r_hash
                    yield _format_sse("ritual", cur_ritual)

                # Timer summary check
                cur_timer = get_timer_summary("365d")
                t_hash = (cur_timer.get("total_sessions"), cur_timer.get("total_minutes"))
                if t_hash != last_timer_hash:
                    last_timer_hash = t_hash
                    yield _format_sse("timersummary", cur_timer)

                # Keepalive comment every 15s
                if now - last_keepalive >= 15:
                    last_keepalive = now
                    yield ": keepalive\n\n"

                time.sleep(1)

        except GeneratorExit:
            logger.info("SSE client disconnected.")
        except Exception as e:
            logger.error("SSE stream error: %s", e)

    return Response(
        event_generator(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
