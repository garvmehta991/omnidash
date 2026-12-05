"""
Academic Deadlines API Endpoints.
"""

import uuid
from flask import Blueprint, jsonify, request
from backend.core.config import settings
from backend.services import (
    load_deadlines,
    save_deadlines,
    toggle_deadline,
    delete_deadline,
)
from api.v1.schemas import validate_deadline_payload, require_json_dict

deadlines_bp = Blueprint("deadlines", __name__)


@deadlines_bp.route("/deadlines", methods=["GET", "POST"])
def api_deadlines():
    if request.method == "POST":
        data, err = require_json_dict()
        if err:
            return err
        valid, err_msg = validate_deadline_payload(data)
        if not valid:
            return jsonify({"status": "error", "message": err_msg}), 400

        title = data.get("title", "").strip()
        course = data.get("course", "").strip()
        due_date = data.get("due_date", "").strip()

        deadlines = load_deadlines(max_completed_age_days=None)

        # Deduplication check for active deadlines
        existing = next(
            (
                d for d in deadlines
                if not d.get("completed")
                and d.get("title", "").strip().lower() == title.lower()
                and (not course or not d.get("course") or d.get("course", "").strip().lower() == course.lower())
            ),
            None
        )
        if existing:
            return jsonify({
                "status": "success",
                "already_exists": True,
                "deadline": existing,
                "deadlines": load_deadlines()
            })

        new_dl = {
            "id": f"dl-{uuid.uuid4().hex[:12]}",
            "title": title,
            "course": course,
            "due_date": due_date,
            "completed": False,
            "completed_at": None,
        }
        deadlines.append(new_dl)
        save_deadlines(deadlines)
        return jsonify({"status": "success", "deadline": new_dl, "deadlines": load_deadlines()})

    include_all = request.args.get("all", "").lower() in ("1", "true")
    retention = None if include_all else getattr(settings, "EVENT_RETENTION_DAYS", 120)
    return jsonify(load_deadlines(max_completed_age_days=retention))


@deadlines_bp.route("/deadlines/<dl_id>/toggle", methods=["POST"])
def api_deadlines_toggle(dl_id):
    dl = toggle_deadline(dl_id)
    if not dl:
        return jsonify({"status": "error", "message": "Deadline not found"}), 404
    return jsonify({"status": "success", "deadline": dl, "deadlines": load_deadlines()})


@deadlines_bp.route("/deadlines/<dl_id>", methods=["DELETE"])
def api_deadlines_delete(dl_id):
    if delete_deadline(dl_id):
        return jsonify({"status": "success", "deadlines": load_deadlines()})
    return jsonify({"status": "error", "message": "Deadline not found"}), 404
