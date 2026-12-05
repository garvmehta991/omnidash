"""
Developer Profiles & Gamification API Endpoints.
"""

import logging
import threading
import time
from flask import Blueprint, jsonify, request
from backend.services import (
    load_config,
    save_config,
    fetch_cf_user_stats,
    get_cf_stats,
    cf_lock,
    cf_cache,
    fetch_leetcode_stats,
    fetch_github_stats,
)
from api.v1.schemas import rate_limit, require_json_dict

logger = logging.getLogger(__name__)
profiles_bp = Blueprint("profiles", __name__)


@profiles_bp.route("/cf-stats", methods=["GET", "POST"])
def api_cf_stats():
    if request.method == "POST":
        data, err = require_json_dict()
        if err:
            return err
        handle = str(data.get("handle", "")).strip()
        if handle:
            save_config({"cf_handle": handle})
            threading.Thread(target=fetch_cf_user_stats, args=(handle,), daemon=True).start()
            return jsonify({"status": "ok", "handle": handle})
        return jsonify({"status": "error", "message": "Handle cannot be empty"}), 400

    force = request.args.get("force", "").lower() in ["1", "true"]
    cfg = load_config()
    cf_handle = cfg.get("cf_handle", "").strip()

    with cf_lock:
        last_epoch = cf_cache.get("last_updated_epoch", 0)

    if cf_handle and (force or (time.time() - last_epoch > 45)):
        threading.Thread(target=fetch_cf_user_stats, args=(cf_handle,), daemon=True).start()

    return jsonify(get_cf_stats())


@profiles_bp.route("/profile", methods=["GET", "POST"])
def api_profile():
    if request.method == "POST":
        data, err = require_json_dict()
        if err:
            return err
        cfg = load_config()
        for field in ["display_name", "batch", "target_role", "cf_handle"]:
            if field in data and str(data[field]).strip():
                cfg[field] = str(data[field]).strip()

        if "handles" in data and isinstance(data["handles"], dict):
            if "handles" not in cfg or not isinstance(cfg["handles"], dict):
                cfg["handles"] = {}
            cfg["handles"].update(data["handles"])
            if cfg["handles"].get("codeforces"):
                cfg["cf_handle"] = cfg["handles"]["codeforces"]

        save_config(cfg)
        cf_handle = cfg.get("cf_handle", "").strip()
        handles = cfg.get("handles", {})
        lc_handle = handles.get("leetcode", "").strip()
        gh_handle = handles.get("github", "").strip()

        if cf_handle:
            threading.Thread(target=fetch_cf_user_stats, args=(cf_handle,), daemon=True).start()
        if lc_handle:
            threading.Thread(target=fetch_leetcode_stats, args=(lc_handle,), daemon=True).start()
        if gh_handle:
            threading.Thread(target=fetch_github_stats, args=(gh_handle,), daemon=True).start()
        return jsonify({"status": "ok", "profile": cfg})

    cfg = load_config()
    res = dict(cfg)
    res["profile"] = cfg
    res["status"] = "ok"
    return jsonify(res)


@profiles_bp.route("/refresh-cf", methods=["GET", "POST"])
@rate_limit(max_requests=60, window_seconds=60.0)
def api_refresh_cf():
    cfg = load_config()
    cf_handle = cfg.get("cf_handle", "").strip()
    handles = cfg.get("handles", {})
    lc_handle = handles.get("leetcode", cf_handle).strip()
    gh_handle = handles.get("github", cf_handle).strip()

    def _do_refresh():
        if cf_handle:
            try:
                fetch_cf_user_stats(cf_handle, force_profile_scrape=True)
            except Exception as e:
                logger.warning("Manual CF refresh error: %s", e)
        if lc_handle:
            try:
                fetch_leetcode_stats(lc_handle)
            except Exception as e:
                logger.warning("Manual LC refresh error: %s", e)
        if gh_handle:
            try:
                fetch_github_stats(gh_handle)
            except Exception as e:
                logger.warning("Manual GH refresh error: %s", e)

    threading.Thread(target=_do_refresh, daemon=True).start()
    return jsonify({"status": "accepted"}), 202


@profiles_bp.route("/cf-handle", methods=["POST"])
def api_cf_handle():
    data, err = require_json_dict()
    if err:
        return err
    handle = str(data.get("handle", "")).strip()
    if handle:
        save_config({"cf_handle": handle})
        threading.Thread(target=fetch_cf_user_stats, args=(handle,), daemon=True).start()
        return jsonify({"status": "success", "handle": handle})
    return jsonify({"status": "error", "message": "Handle cannot be empty"}), 400

