"""
Daily Ritual Commitments & Streak API Endpoints.
"""

from flask import Blueprint, jsonify, request
from backend.services import db_get_ritual_status, db_save_ritual_status

ritual_bp = Blueprint("ritual", __name__)


@ritual_bp.route("/ritual", methods=["GET"])
def api_get_ritual():
    target_date = request.args.get("date")
    data = db_get_ritual_status(target_date)
    return jsonify({"status": "success", **data})


@ritual_bp.route("/ritual", methods=["POST"])
def api_save_ritual():
    payload = request.get_json(silent=True) or {}
    target_date = payload.get("date")
    math = bool(payload.get("math", False))
    prob = bool(payload.get("prob", False))
    cp = bool(payload.get("cp", False))
    course = bool(payload.get("course", False) or payload.get("os", False))

    updated = db_save_ritual_status(
        target_date=target_date,
        math=math,
        prob=prob,
        cp=cp,
        course=course,
    )
    return jsonify({"status": "success", **updated})
