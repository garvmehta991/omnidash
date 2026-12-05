"""
Timer Sessions API Endpoints.
"""

from flask import Blueprint, jsonify, request
from backend.services import (
    load_timer_sessions,
    add_timer_session,
    delete_timer_session,
    clear_all_timer_sessions,
    get_timer_summary,
)
from api.v1.schemas import validate_timer_payload, require_json_dict

timer_bp = Blueprint("timer", __name__)


@timer_bp.route("/timer/summary", methods=["GET"])
def api_get_timer_summary():
    range_param = request.args.get("range", "365d")
    summary = get_timer_summary(range_param)
    return jsonify({"status": "ok", "summary": summary})


@timer_bp.route("/timer/sessions", methods=["GET"])
def api_get_timer_sessions():
    sessions = load_timer_sessions()
    return jsonify({"status": "ok", "sessions": sessions})


@timer_bp.route("/timer/sessions", methods=["POST"])
def api_add_timer_session():
    data, err = require_json_dict()
    if err:
        return err
    valid, err_msg = validate_timer_payload(data)
    if not valid:
        return jsonify({"status": "error", "message": err_msg}), 400

    label = str(data.get("label") or "Unknown Session")
    duration_ms = data.get("duration_ms", 0)
    session_id = data.get("id")
    timestamp = data.get("timestamp")
    new_session = add_timer_session(label, duration_ms, session_id=session_id, timestamp=timestamp)
    if not new_session:
        return jsonify({"status": "error", "message": "Invalid duration"}), 400
    return jsonify({"status": "ok", "session": new_session})


@timer_bp.route("/timer/sessions", methods=["DELETE"])
def api_delete_timer_session():
    data = request.get_json(silent=True)
    if data is not None and not isinstance(data, dict):
        return jsonify({"status": "error", "message": "Payload must be a JSON object"}), 400
    data = data or {}
    session_id = str(data.get("id") or request.args.get("id") or "").strip()
    if not session_id:
        return jsonify({"status": "error", "message": "No session id provided"}), 400
    if session_id in ("all", "clear", "*"):
        clear_all_timer_sessions()
        return jsonify({"status": "ok", "cleared": True})
    delete_timer_session(session_id)
    return jsonify({"status": "ok"})
