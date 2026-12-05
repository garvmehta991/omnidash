"""
Quant Interview Puzzles API Endpoints.
"""

from flask import Blueprint, jsonify, request, Response
from backend.services import (
    get_daily_puzzle,
    get_puzzles_payload,
    get_random_puzzle,
    db_get_mastered_puzzle_ids,
    db_is_puzzle_mastered,
    db_set_puzzle_mastered,
    db_bulk_sync_mastered_puzzles,
)

puzzles_bp = Blueprint("puzzles", __name__)


@puzzles_bp.route("/puzzles")
def api_puzzles():
    limit = request.args.get("limit", type=int)
    if limit == 1 or request.args.get("first") or request.args.get("daily"):
        daily = get_daily_puzzle()
        return jsonify({
            "status": "ok",
            "total": 1,
            "puzzles": [daily] if daily else []
        })

    json_bytes, _, etag, _ = get_puzzles_payload()

    if_none_match = request.headers.get("If-None-Match")
    if if_none_match and if_none_match == etag:
        return Response(status=304, headers={"ETag": etag, "Cache-Control": "public, max-age=300"})

    resp = Response(json_bytes, mimetype="application/json")
    resp.headers["ETag"] = etag
    resp.headers["Cache-Control"] = "public, max-age=300"
    return resp


@puzzles_bp.route("/puzzles/daily")
def api_puzzles_daily():
    daily = get_daily_puzzle()
    if not daily:
        return jsonify({"status": "error", "message": "No puzzles found"}), 404
    return jsonify({"status": "ok", "puzzle": daily})


@puzzles_bp.route("/puzzles/random")
def api_puzzles_random():
    puzzle = get_random_puzzle()
    if not puzzle:
        return jsonify({"status": "error", "message": "No puzzles found"}), 404
    return jsonify({"status": "ok", "puzzle": puzzle})


@puzzles_bp.route("/puzzles/mastered")
def api_puzzles_mastered():
    """Returns all mastered puzzle IDs from server SQLite."""
    mastered = db_get_mastered_puzzle_ids()
    return jsonify({
        "status": "ok",
        "count": len(mastered),
        "mastered": mastered,
    })


@puzzles_bp.route("/puzzles/<puzzle_id>/master", methods=["POST"])
def api_puzzles_toggle_master(puzzle_id: str):
    """Marks or unmarks a puzzle as mastered in SQLite."""
    data = request.get_json(silent=True) or {}
    if "mastered" in data:
        is_mastered = bool(data["mastered"])
    else:
        is_mastered = not db_is_puzzle_mastered(puzzle_id)

    title = str(data.get("title", ""))
    db_set_puzzle_mastered(puzzle_id, title=title, mastered=is_mastered)
    all_mastered = db_get_mastered_puzzle_ids()
    return jsonify({
        "status": "ok",
        "puzzle_id": puzzle_id,
        "mastered": is_mastered,
        "total_mastered": len(all_mastered),
    })


@puzzles_bp.route("/puzzles/mastered/sync", methods=["POST"])
def api_puzzles_sync_mastered():
    """Bulk syncs client-side mastered IDs/titles into server SQLite source of truth."""
    data = request.get_json(silent=True) or {}
    client_mastered = data.get("mastered", [])
    if not isinstance(client_mastered, list):
        client_mastered = []

    merged = db_bulk_sync_mastered_puzzles(client_mastered)
    return jsonify({
        "status": "ok",
        "count": len(merged),
        "mastered": merged,
    })
