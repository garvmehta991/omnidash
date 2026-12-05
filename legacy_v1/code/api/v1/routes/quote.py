"""
OmniDash Daily Quote API Blueprint
Exposes endpoints for retrieving and refreshing the non-looping daily quote.
"""

from flask import Blueprint, jsonify, request
from backend.services.quote import get_daily_quote

quote_bp = Blueprint("quote", __name__)


@quote_bp.route("/quote", methods=["GET"])
def api_get_quote():
    """
    Returns today's daily quote without looping.
    Optional query parameters:
      - refresh=1: forces selecting a fresh non-repeating quote
      - date=YYYY-MM-DD: inspect quote for a specific date
    """
    force_refresh = request.args.get("refresh", "0").lower() in ("1", "true", "yes")
    target_date = request.args.get("date", None)
    result = get_daily_quote(force_refresh=force_refresh, target_date=target_date)
    return jsonify({
        "status": "ok",
        "text": result["text"],
        "author": result["author"],
        "date": result["date"],
        "source": result["source"],
    })


@quote_bp.route("/quote/refresh", methods=["POST"])
def api_refresh_quote():
    """
    Forces fetching/selecting a new, non-repeating quote for today.
    """
    result = get_daily_quote(force_refresh=True)
    return jsonify({
        "status": "ok",
        "message": "Quote refreshed successfully",
        "text": result["text"],
        "author": result["author"],
        "date": result["date"],
        "source": result["source"],
    })
