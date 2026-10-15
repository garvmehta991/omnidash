"""
System & User Configuration API Endpoints.
"""

import threading
from flask import Blueprint, jsonify, request
from backend.services import load_config, save_config, fetch_cf_user_stats

config_bp = Blueprint("config_routes", __name__)


@config_bp.route("/config", methods=["GET", "POST"])
def api_config():
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        save_config(data)
        cf_handle = data.get("cf_handle", "").strip()
        if cf_handle:
            threading.Thread(target=fetch_cf_user_stats, args=(cf_handle,), daemon=True).start()
        return jsonify({"status": "success", "config": load_config()})
    return jsonify(load_config())
