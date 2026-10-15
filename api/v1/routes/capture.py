"""
Phone Quick-Capture API Endpoints (Mission E3).
"""

from flask import Blueprint, jsonify, request
from backend.services.capture import parse_and_capture
from backend.services.db import db_get_quick_notes, db_delete_quick_note

capture_bp = Blueprint("capture", __name__)


@capture_bp.route("/quick-capture", methods=["GET", "POST"])
def api_quick_capture():
    """
    Single-line quick capture endpoint.
    Accepts JSON body, form-encoded payload, or query parameter 'text'/'q'.
    Ideal for iOS Shortcuts, Android Tasker, and phone widgets.
    """
    text = ""
    capture_type = None

    if request.is_json and request.json:
        text = str(request.json.get("text") or request.json.get("line") or request.json.get("q") or "").strip()
        capture_type = request.json.get("type")
    elif request.form:
        text = str(request.form.get("text") or request.form.get("line") or request.form.get("q") or "").strip()
        capture_type = request.form.get("type")

    if not text and request.args.get("text"):
        text = str(request.args.get("text")).strip()
    elif not text and request.args.get("q"):
        text = str(request.args.get("q")).strip()
    if not capture_type and request.args.get("type"):
        capture_type = request.args.get("type")

    if not text:
        return jsonify({
            "status": "error",
            "message": "Missing 'text' parameter. Usage: POST /api/quick-capture with {'text': '...'}",
        }), 400

    result = parse_and_capture(text, capture_type=capture_type)
    status_code = 200 if result.get("status") == "success" else 400
    return jsonify(result), status_code


@capture_bp.route("/quick-notes", methods=["GET"])
def api_get_quick_notes():
    """Returns recent quick notes stored in SQLite."""
    limit = request.args.get("limit", 50, type=int)
    notes = db_get_quick_notes(limit=limit)
    return jsonify({"status": "success", "notes": notes})


@capture_bp.route("/quick-notes/<note_id>", methods=["DELETE"])
def api_delete_quick_note(note_id):
    """Deletes a quick note by id."""
    ok = db_delete_quick_note(note_id)
    if ok:
        return jsonify({"status": "success", "message": "Note deleted"})
    return jsonify({"status": "error", "message": "Note not found"}), 404
