"""
Typing Snippets Database API Endpoints.
"""

from flask import Blueprint, jsonify, request
from backend.services import (
    add_typing_snippet,
    load_typing_snippets,
    load_typing_stats,
    save_typing_stats,
)
from api.v1.schemas import validate_typing_snippet_payload, rate_limit

typing_bp = Blueprint("typing", __name__)


@typing_bp.route("/typing", methods=["GET", "POST"])
@typing_bp.route("/typing/add-snippet", methods=["POST"])
@rate_limit(max_requests=60, window_seconds=60.0)
def api_typing_snippets():
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        valid, err_msg = validate_typing_snippet_payload(data)
        if not valid:
            return jsonify({"status": "error", "message": err_msg}), 400

        ok, status_code, payload = add_typing_snippet(
            title=data.get("title", ""),
            category=data.get("category", "algebra"),
            code=data.get("code", ""),
            password=data.get("password", ""),
            snippet_id=data.get("id"),
            category_label=data.get("categoryLabel"),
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
        data = request.get_json(silent=True) or {}
        saved = save_typing_stats(data)
        return jsonify({"status": "ok", "stats": saved})
    return jsonify({"status": "ok", "stats": load_typing_stats()})
