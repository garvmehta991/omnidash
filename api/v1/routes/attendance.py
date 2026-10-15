"""
Course Attendance API Endpoints.
Provides routes to log slot attendance, toggle status, update baseline numbers,
and fetch aggregated summaries with 75% warning thresholds.
"""

from flask import Blueprint, jsonify, request
from api.v1.schemas import require_json_dict
from backend.services.attendance import (
    get_attendance_summary,
    log_attendance,
    toggle_attendance,
    delete_attendance,
    check_attendance_and_notify,
    update_course_baseline,
)
from backend.services.db import db_get_attendance_records

attendance_bp = Blueprint("attendance", __name__)


@attendance_bp.route("/attendance/summary", methods=["GET"])
@attendance_bp.route("/attendance", methods=["GET"])
def api_attendance_summary():
    """Returns aggregated attendance metrics for all courses."""
    threshold = request.args.get("threshold", 75.0, type=float)
    summary = get_attendance_summary(threshold_pct=threshold)
    return jsonify({"status": "success", "summary": summary})


@attendance_bp.route("/attendance/records", methods=["GET"])
def api_attendance_records():
    """Returns attendance log entries with optional course/date filtering."""
    course_code = request.args.get("course_code")
    date = request.args.get("date")
    limit = request.args.get("limit", 100, type=int)
    records = db_get_attendance_records(course_code=course_code, date=date, limit=limit)
    return jsonify({"status": "success", "records": records})


@attendance_bp.route("/attendance/log", methods=["POST"])
def api_attendance_log():
    """Logs attendance for a course slot."""
    data, err = require_json_dict()
    if err:
        return err

    course_code = data.get("course_code")
    if not course_code or not isinstance(course_code, str):
        return jsonify({"status": "error", "message": "Missing or invalid 'course_code'"}), 400

    date = data.get("date")
    slot_id = data.get("slot_id")
    status = str(data.get("status", "attended")).strip().lower()
    if status not in ("attended", "missed"):
        return jsonify({"status": "error", "message": "Invalid status, must be 'attended' or 'missed'"}), 400
    notes = str(data.get("notes", ""))

    res = log_attendance(
        course_code=course_code.strip(),
        date=str(date).strip() if date else None,
        slot_id=str(slot_id).strip() if slot_id else None,
        status=status,
        notes=notes.strip(),
    )
    return jsonify(res), 200


@attendance_bp.route("/attendance/toggle", methods=["POST"])
def api_attendance_toggle():
    """Toggles or cycles attendance for a course slot."""
    data, err = require_json_dict()
    if err:
        return err

    course_code = data.get("course_code")
    if not course_code or not isinstance(course_code, str):
        return jsonify({"status": "error", "message": "Missing or invalid 'course_code'"}), 400

    date = data.get("date")
    slot_id = data.get("slot_id")

    res = toggle_attendance(
        course_code=course_code.strip(),
        date=str(date).strip() if date else None,
        slot_id=str(slot_id).strip() if slot_id else None,
    )
    return jsonify(res), 200


@attendance_bp.route("/attendance/baseline", methods=["POST"])
def api_attendance_baseline():
    """Updates baseline attendance counts for a course."""
    data, err = require_json_dict()
    if err:
        return err

    course_code = data.get("course_code")
    if not course_code or not isinstance(course_code, str):
        return jsonify({"status": "error", "message": "Missing or invalid 'course_code'"}), 400

    try:
        base_attended = int(data.get("base_attended", 0))
        base_missed = int(data.get("base_missed", 0))
    except (TypeError, ValueError):
        return jsonify({"status": "error", "message": "base_attended and base_missed must be integers"}), 400

    res = update_course_baseline(
        course_code=course_code.strip(),
        base_attended=base_attended,
        base_missed=base_missed,
    )
    return jsonify(res), 200


@attendance_bp.route("/attendance", methods=["DELETE"])
def api_attendance_delete():
    """Deletes an attendance entry."""
    data, err = require_json_dict()
    if err:
        # Fallback to query arguments if body is empty
        record_id = request.args.get("record_id")
        course_code = request.args.get("course_code")
        date = request.args.get("date")
        slot_id = request.args.get("slot_id")
    else:
        record_id = data.get("record_id")
        course_code = data.get("course_code")
        date = data.get("date")
        slot_id = data.get("slot_id")

    if not record_id and not course_code:
        return jsonify({"status": "error", "message": "Missing 'record_id' or 'course_code'"}), 400

    ok = delete_attendance(
        course_code=course_code.strip() if course_code else None,
        date=str(date).strip() if date else None,
        slot_id=str(slot_id).strip() if slot_id else None,
        record_id=str(record_id).strip() if record_id else None,
    )
    summary = get_attendance_summary()
    return jsonify({"status": "success", "deleted": ok, "summary": summary}), 200


@attendance_bp.route("/attendance/check-alerts", methods=["POST"])
def api_attendance_check_alerts():
    """Checks attendance across all courses and fires ntfy alerts for near-threshold courses."""
    notified = check_attendance_and_notify()
    return jsonify({"status": "success", "notified": notified})
