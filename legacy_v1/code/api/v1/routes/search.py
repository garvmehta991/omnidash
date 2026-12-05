"""
OmniDash Full-Text Search API Endpoints (Mission 15).
"""

import logging
from flask import Blueprint, jsonify, request
from backend.services.search import search_fts, index_vault_and_puzzles

logger = logging.getLogger(__name__)
search_bp = Blueprint("search", __name__)


@search_bp.route("/search", methods=["GET"])
def api_search():
    q = request.args.get("q", "").strip()
    scope = request.args.get("scope", "all").strip().lower()
    try:
        limit = min(request.args.get("limit", default=30, type=int), 100)
    except Exception:
        limit = 30

    if not q:
        return jsonify({"status": "ok", "query": "", "results": []})

    try:
        results = search_fts(q, scope=scope if scope in ("vault", "puzzles") else None, limit=limit)
    except Exception as e:
        logger.warning("FTS search encountered error: %s", e)
        results = []

    return jsonify({
        "status": "ok",
        "query": q,
        "scope": scope,
        "count": len(results),
        "results": results
    })


@search_bp.route("/search/reindex", methods=["POST"])
def api_reindex():
    try:
        stats = index_vault_and_puzzles(force=True)
        return jsonify({"status": "ok", "stats": stats})
    except Exception as e:
        logger.warning("Search reindexing failed: %s", e)
        return jsonify({"status": "error", "message": f"Reindexing failed: {e}"}), 400

