"""
Typing Snippets Database API Endpoints.
"""

from flask import Blueprint, jsonify, request
from backend.services import (
    add_typing_snippet,
    load_typing_snippets,
    load_typing_stats,
    save_typing_stats,
    reset_typing_stats,
)
from api.v1.schemas import validate_typing_snippet_payload, rate_limit, require_json_dict

typing_bp = Blueprint("typing", __name__)


@typing_bp.route("/typing", methods=["GET", "POST"])
@typing_bp.route("/typing/add-snippet", methods=["POST"])
@rate_limit(max_requests=60, window_seconds=60.0)
def api_typing_snippets():
    if request.method == "POST":
        data, err = require_json_dict()
        if err:
            return err
        valid, err_msg = validate_typing_snippet_payload(data)
        if not valid:
            return jsonify({"status": "error", "message": err_msg}), 400

        ok, status_code, payload = add_typing_snippet(
            title=str(data.get("title", "")),
            category=str(data.get("category", "algebra")),
            code=str(data.get("code", "")),
            password=str(data.get("password", "")),
            snippet_id=str(data.get("id")) if data.get("id") is not None else None,
            category_label=str(data.get("categoryLabel")) if data.get("categoryLabel") is not None else None,
        )
        return jsonify(payload), status_code

    category = request.args.get("category")
    snippets = load_typing_snippets(category=category)
    return jsonify({
        "status": "ok",
        "total": len(snippets),
        "snippets": snippets,
        "stats": load_typing_stats(),
    })


@typing_bp.route("/typing/stats", methods=["GET", "POST"])
def api_typing_stats():
    if request.method == "POST":
        data, err = require_json_dict()
        if err:
            return err
        saved = save_typing_stats(data)
        return jsonify({"status": "ok", "stats": saved})
    return jsonify({"status": "ok", "stats": load_typing_stats()})


@typing_bp.route("/typing/stats/clear", methods=["POST"])
def api_typing_stats_clear():
    cleared = reset_typing_stats()
    return jsonify({"status": "ok", "stats": cleared})

