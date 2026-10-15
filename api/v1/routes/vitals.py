"""
System Vitals, Status, and Documentation Markdown Endpoints.
"""

from datetime import datetime
import os
from flask import Blueprint, jsonify, Response
from backend.core.config import settings
from backend.core.timeutil import IST
from backend.services import get_system_vitals, load_config, get_contest_data, get_cf_stats

vitals_bp = Blueprint("vitals", __name__)


@vitals_bp.route("/roadmap-file")
def api_roadmap_file():
    if os.path.exists(settings.ROADMAP_FILE):
        with open(settings.ROADMAP_FILE, "r", encoding="utf-8") as f:
            content = f.read()
        return Response(content, mimetype="text/markdown; charset=utf-8")
    return "Roadmap file not found", 404


@vitals_bp.route("/concepts-file")
def api_concepts_file():
    if os.path.exists(settings.CONCEPTS_FILE):
        with open(settings.CONCEPTS_FILE, "r", encoding="utf-8") as f:
            content = f.read()
        return Response(content, mimetype="text/markdown; charset=utf-8")
    return "Concepts syllabus file not found", 404


@vitals_bp.route("/vitals")
def api_vitals():
    return jsonify(get_system_vitals())


@vitals_bp.route("/status")
def api_status():
    vitals = get_system_vitals()
    cfg = load_config()
    contest_data = get_contest_data()
    cf_stats = get_cf_stats()
    now_ist = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
    return jsonify({
        "status": "healthy",
        "service": "omnidash",
        "current_time_ist": now_ist,
        "cpu_percent": vitals["cpu_percent"],
        "memory": vitals["memory"],
        "uptime": vitals["uptime"],
        "cf_handle": cfg.get("cf_handle", ""),
        "clist_enabled": contest_data["cache_info"]["clist_enabled"],
        "contests_cached": len(contest_data["contests"]),
        "contests_last_updated": contest_data["cache_info"].get("last_updated_ist", "Never"),
        "cf_last_updated": cf_stats.get("last_updated_ist", "Never"),
    })
