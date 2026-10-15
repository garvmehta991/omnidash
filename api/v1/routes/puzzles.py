"""
Quant Interview Puzzles API Endpoints.
"""

from flask import Blueprint, jsonify, request, Response
from backend.services import (
    get_daily_puzzle,
    get_puzzles_payload,
    get_random_puzzle,
    get_puzzle_reviews,
    save_puzzle_reviews,
)

puzzles_bp = Blueprint("puzzles", __name__)


@puzzles_bp.route("/puzzles/reviews", methods=["GET"])
def api_get_puzzle_reviews():
    return jsonify({"status": "ok", "reviews": get_puzzle_reviews()})


@puzzles_bp.route("/puzzles/reviews", methods=["POST"])
def api_save_puzzle_reviews():
    payload = request.get_json(silent=True) or {}
    reviews = payload.get("reviews", {})
    saved = save_puzzle_reviews(reviews)
    return jsonify({"status": "ok", "reviews": saved})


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
