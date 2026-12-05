"""
Mental Math & Zetamac Mastery Database API Endpoints.
"""

from flask import Blueprint, jsonify, request
from backend.services import (
    load_math_mastery,
    save_math_mastery,
    reset_math_mode_lap,
    UNIVERSE_SIZES,
)
from api.v1.schemas import rate_limit, require_json_dict

math_bp = Blueprint("math", __name__)


@math_bp.route("/math/mastery", methods=["GET", "POST"])
@rate_limit(max_requests=120, window_seconds=60.0)
def api_math_mastery():
    if request.method == "POST":
        data, err = require_json_dict()
        if err:
            return err
        saved = save_math_mastery(data)
        return jsonify({
            "status": "ok",
            "mastery": saved,
            "universeSizes": UNIVERSE_SIZES,
        })

    mastery = load_math_mastery()
    return jsonify({
        "status": "ok",
        "mastery": mastery,
        "universeSizes": UNIVERSE_SIZES,
    })


@math_bp.route("/math/reset", methods=["POST"])
@rate_limit(max_requests=30, window_seconds=60.0)
def api_math_reset():
    data, err = require_json_dict()
    if err:
        return err

    mode_id = str(data.get("mode", ""))
    force = bool(data.get("force", False))
    success, message, state = reset_math_mode_lap(mode_id=mode_id, force=force)
    if not success:
        return jsonify({"status": "error", "message": message, "mastery": state}), 400

    return jsonify({
        "status": "ok",
        "message": message,
        "mastery": state,
    })
