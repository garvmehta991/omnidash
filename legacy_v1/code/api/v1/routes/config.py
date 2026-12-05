"""
System & User Configuration API Endpoints.
"""

import threading
from flask import Blueprint, jsonify, request
from backend.services import load_config, save_config, fetch_cf_user_stats
from api.v1.schemas import require_json_dict

config_bp = Blueprint("config_routes", __name__)


@config_bp.route("/config", methods=["GET", "POST"])
def api_config():
    if request.method == "POST":
        data, err = require_json_dict()
        if err:
            return err
        save_config(data)
        cf_handle = str(data.get("cf_handle", "")).strip()
        if cf_handle:
            threading.Thread(target=fetch_cf_user_stats, args=(cf_handle,), daemon=True).start()
        cfg = load_config()
        cfg.pop("admin_password", None)
        return jsonify({"status": "success", "config": cfg})
    cfg = load_config()
    cfg.pop("admin_password", None)
    return jsonify(cfg)
