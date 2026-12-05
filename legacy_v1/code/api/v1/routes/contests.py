"""
Programming Contests API Endpoints.
"""

from flask import Blueprint, jsonify
from backend.services import get_contest_data, refresh_contests, load_config, fetch_cf_user_stats

contests_bp = Blueprint("contests", __name__)


@contests_bp.route("/contests")
def api_contests():
    data = get_contest_data()
    if "last_updated_ist" not in data and "cache_info" in data:
        data["last_updated_ist"] = data["cache_info"].get("last_updated_ist", "")
    return jsonify(data)


@contests_bp.route("/refresh-contests", methods=["POST"])
def api_refresh_contests():
    refresh_contests(load_config, fetch_cf_user_stats)
    data = get_contest_data()
    if "last_updated_ist" not in data and "cache_info" in data:
        data["last_updated_ist"] = data["cache_info"].get("last_updated_ist", "")
    return jsonify(data)
