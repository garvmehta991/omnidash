"""
Weekly Digest API Endpoints (Mission E3).
"""

from flask import Blueprint, jsonify, request
from backend.services.digest import compile_weekly_digest, send_weekly_digest

digest_bp = Blueprint("digest", __name__)


@digest_bp.route("/digest/summary", methods=["GET"])
def api_digest_summary():
    """Returns compiled weekly metrics, XP, upcoming deadlines, and streak."""
    digest = compile_weekly_digest()
    return jsonify({"status": "success", "digest": digest})


@digest_bp.route("/digest/send", methods=["POST"])
def api_digest_send():
    """Triggers delivery of the weekly digest push notification."""
    force = False
    if request.is_json and request.json:
        force = bool(request.json.get("force", False))
    elif request.args.get("force"):
        force = request.args.get("force", "").lower() in ("true", "1", "yes")

    res = send_weekly_digest(force=force)
    return jsonify(res), 200
