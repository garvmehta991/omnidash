from flask import Blueprint, jsonify, request, Response
import os
import logging
import threading
import time
import uuid
from datetime import datetime
from backend.core.config import settings
from backend.services import (
    get_system_vitals,
    load_config,
    save_config,
    get_contest_data,
    refresh_contests,
    fetch_cf_user_stats,
    get_cf_stats,
    build_vault_tree,
    delete_vault_item,
    create_vault_folder,
    save_vault_upload,
    rename_vault_item,
    batch_delete_vault_items,
    move_vault_items,
    load_timer_sessions,
    add_timer_session,
    delete_timer_session,
    clear_all_timer_sessions,
    get_daily_puzzle,
    get_puzzles_payload,
    get_random_puzzle,
    add_typing_snippet,
    load_typing_snippets,
    load_typing_stats,
    save_typing_stats,
    cf_lock,
    cf_cache,
    fetch_leetcode_stats,
    fetch_github_stats,
    load_courses,
    save_courses,
    load_deadlines,
    save_deadlines,
    toggle_deadline,
    delete_deadline,
    db_get_ritual_status,
    db_save_ritual_status,
)

logger = logging.getLogger("omnidash.api")
IST = settings.IST
api_bp = Blueprint('api', __name__, url_prefix='/api')
ROADMAP_FILE = settings.ROADMAP_FILE
CONCEPTS_FILE = settings.CONCEPTS_FILE


@api_bp.route("/roadmap-file")
def api_roadmap_file():
    if os.path.exists(ROADMAP_FILE):
        with open(ROADMAP_FILE, "r", encoding="utf-8") as f:
            content = f.read()
        return Response(content, mimetype="text/markdown; charset=utf-8")
    return "Roadmap file not found", 404


@api_bp.route("/concepts-file")
def api_concepts_file():
    if os.path.exists(CONCEPTS_FILE):
        with open(CONCEPTS_FILE, "r", encoding="utf-8") as f:
            content = f.read()
        return Response(content, mimetype="text/markdown; charset=utf-8")
    return "Concepts syllabus file not found", 404


# ==============================================================================
# System Vitals & Status API
# ==============================================================================
@api_bp.route("/vitals")
def api_vitals():
    return jsonify(get_system_vitals())


@api_bp.route("/status")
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


# ==============================================================================
# Programming Contests API
# ==============================================================================
@api_bp.route("/contests")
def api_contests():
    data = get_contest_data()
    if "last_updated_ist" not in data and "cache_info" in data:
        data["last_updated_ist"] = data["cache_info"].get("last_updated_ist", "")
    return jsonify(data)


@api_bp.route("/refresh-contests", methods=["POST"])
def api_refresh_contests():
    refresh_contests(load_config, fetch_cf_user_stats)
    data = get_contest_data()
    if "last_updated_ist" not in data and "cache_info" in data:
        data["last_updated_ist"] = data["cache_info"].get("last_updated_ist", "")
    return jsonify(data)


# ==============================================================================
# Drive / Vault Filesystem API
# ==============================================================================
@api_bp.route("/vault/tree", methods=["GET"])
def api_vault_tree():
    tree = build_vault_tree()
    files = [f for f in tree if f.get("type") == "file"]
    return jsonify({"status": "ok", "tree": tree, "files": files})


@api_bp.route("/vault/files", methods=["GET"])
def api_vault_files():
    tree = build_vault_tree()
    def get_all_files(items):
        res = []
        for item in items:
            if item.get("type") == "file":
                res.append(item)
            elif item.get("type") == "folder" and "children" in item:
                res.extend(get_all_files(item["children"]))
        return res
    return jsonify({"status": "ok", "files": get_all_files(tree)})


@api_bp.route("/vault/files/<path:filename>", methods=["DELETE"])
def api_vault_delete_file_compat(filename):
    success, message = delete_vault_item(filename)
    if not success:
        return jsonify({"status": "error", "message": message}), 400
    return jsonify({"status": "ok", "message": message})


@api_bp.route("/vault/mkdir", methods=["POST"])
def api_vault_mkdir():
    data = request.get_json() or {}
    path = data.get("path", "").strip()
    success, message = create_vault_folder(path)
    if not success:
        return jsonify({"status": "error", "message": message}), 400
    return jsonify({"status": "ok", "message": message})


@api_bp.route("/vault/upload", methods=["POST"])
def api_vault_upload():
    if "file" not in request.files:
        return jsonify({"status": "error", "message": "No file uploaded"}), 400
    file_obj = request.files["file"]
    path_param = request.form.get("path", "").strip()

    success, res = save_vault_upload(file_obj, path_param)
    if not success:
        return jsonify({"status": "error", "message": res.get("message", "Upload failed")}), 400
    return jsonify({"status": "ok", **res})


@api_bp.route("/vault/rename", methods=["POST"])
def api_vault_rename():
    data = request.get_json() or {}
    old_path = data.get("old_path", "").strip()
    new_path = data.get("new_path", "").strip()
    success, msg = rename_vault_item(old_path, new_path)
    if not success:
        return jsonify({"status": "error", "message": msg}), 400
    return jsonify({"status": "ok", "message": msg})


@api_bp.route("/vault/delete", methods=["POST", "DELETE"])
def api_vault_delete():
    data = request.get_json() or {}
    path = data.get("path", "").strip() or request.args.get("path", "")
    success, msg = delete_vault_item(path)
    if not success:
        return jsonify({"status": "error", "message": msg}), 404
    return jsonify({"status": "ok", "message": msg})


@api_bp.route("/vault/batch-delete", methods=["POST"])
def api_vault_batch_delete():
    data = request.get_json() or {}
    paths = data.get("paths") or []
    res = batch_delete_vault_items(paths)
    return jsonify({"status": "ok", **res})


@api_bp.route("/vault/move", methods=["POST"])
def api_vault_move():
    data = request.get_json() or {}
    sources = data.get("source_paths") or []
    if not sources and data.get("source_path"):
        sources = [data.get("source_path")]
    target_folder = data.get("target_folder", "").strip()

    res = move_vault_items(sources, target_folder)
    if res.get("status") == "error":
        return jsonify(res), 400
    return jsonify(res)


@api_bp.route("/timer/sessions", methods=["GET"])
def api_get_timer_sessions():
    sessions = load_timer_sessions()
    return jsonify({"status": "ok", "sessions": sessions})


@api_bp.route("/timer/sessions", methods=["POST"])
def api_add_timer_session():
    data = request.get_json() or {}
    label = data.get("label", "Unknown Session")
    duration_ms = data.get("duration_ms", 0)
    session_id = data.get("id")
    timestamp = data.get("timestamp")
    new_session = add_timer_session(label, duration_ms, session_id=session_id, timestamp=timestamp)
    if not new_session:
        return jsonify({"status": "error", "message": "Invalid duration"}), 400
    return jsonify({"status": "ok", "session": new_session})


@api_bp.route("/timer/sessions", methods=["DELETE"])
def api_delete_timer_session():
    data = request.get_json() or {}
    session_id = data.get("id")
    if not session_id:
        return jsonify({"status": "error", "message": "No session id provided"}), 400
    if session_id in ("all", "clear", "*"):
        clear_all_timer_sessions()
        return jsonify({"status": "ok", "cleared": True})
    delete_timer_session(session_id)
    return jsonify({"status": "ok"})


# ==============================================================================
# Quant Interview Puzzles API
# ==============================================================================
@api_bp.route("/puzzles")
def api_puzzles():
    limit = request.args.get("limit", type=int)
    if limit == 1 or request.args.get("first") or request.args.get("daily"):
        daily = get_daily_puzzle()
        return jsonify({
            "status": "ok",
            "total": 1,
            "puzzles": [daily] if daily else []
        })

    json_bytes, gzip_bytes, etag, total = get_puzzles_payload()

    if_none_match = request.headers.get("If-None-Match")
    if if_none_match and if_none_match == etag:
        return Response(status=304, headers={"ETag": etag, "Cache-Control": "public, max-age=300"})

    accept_encoding = request.headers.get("Accept-Encoding", "")
    if "gzip" in accept_encoding and gzip_bytes:
        resp = Response(gzip_bytes, mimetype="application/json")
        resp.headers["Content-Encoding"] = "gzip"
        resp.headers["Content-Length"] = str(len(gzip_bytes))
    else:
        resp = Response(json_bytes, mimetype="application/json")
        resp.headers["Content-Length"] = str(len(json_bytes))

    resp.headers["ETag"] = etag
    resp.headers["Cache-Control"] = "public, max-age=300"
    return resp


@api_bp.route("/puzzles/daily")
def api_puzzles_daily():
    daily = get_daily_puzzle()
    if not daily:
        return jsonify({"status": "error", "message": "No puzzles found"}), 404
    return jsonify({"status": "ok", "puzzle": daily})


@api_bp.route("/puzzles/random")
def api_puzzles_random():
    puzzle = get_random_puzzle()
    if not puzzle:
        return jsonify({"status": "error", "message": "No puzzles found"}), 404
    return jsonify({"status": "ok", "puzzle": puzzle})


# ==============================================================================
# Typing Snippets Database API (/api/typing & /api/v1/typing)
# ==============================================================================
@api_bp.route("/typing", methods=["GET", "POST"])
def api_typing_snippets():
    if request.method == "POST":
        data = request.get_json() or {}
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


@api_bp.route("/typing/stats", methods=["GET", "POST"])
def api_typing_stats():
    if request.method == "POST":
        data = request.get_json() or {}
        saved = save_typing_stats(data)
        return jsonify({"status": "ok", "stats": saved})
    return jsonify({"status": "ok", "stats": load_typing_stats()})


# ==============================================================================
# Developer Profiles & Gamification API
# ==============================================================================
@api_bp.route("/cf-stats", methods=["GET", "POST"])
def api_cf_stats():
    if request.method == "POST":
        data = request.get_json() or {}
        handle = data.get("handle", "").strip()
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


@api_bp.route("/profile", methods=["GET", "POST"])
def api_profile():
    if request.method == "POST":
        data = request.get_json() or {}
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


@api_bp.route("/refresh-cf", methods=["GET", "POST"])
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


@api_bp.route("/cf-handle", methods=["POST"])
def api_cf_handle():
    data = request.get_json() or {}
    handle = data.get("handle", "").strip()
    if handle:
        save_config({"cf_handle": handle})
        threading.Thread(target=fetch_cf_user_stats, args=(handle,), daemon=True).start()
        return jsonify({"status": "success", "handle": handle})
    return jsonify({"status": "error", "message": "Handle cannot be empty"}), 400


# ==============================================================================
# Configuration, Courses & Academic Deadlines API
# ==============================================================================
@api_bp.route("/courses", methods=["GET", "POST"])
def api_courses():
    if request.method == "POST":
        data = request.get_json() or {}
        courses = load_courses()
        if "code" in data and "url" in data:
            c_code = data["code"]
            if c_code in courses:
                courses[c_code]["url"] = data["url"]
        elif "courses" in data and isinstance(data["courses"], dict):
            for c_id, val in data["courses"].items():
                if c_id in courses:
                    if isinstance(val, str):
                        courses[c_id]["url"] = val
                    elif isinstance(val, dict):
                        courses[c_id].update(val)
        else:
            for c_id, val in data.items():
                if c_id in courses:
                    if isinstance(val, str):
                        courses[c_id]["url"] = val
                    elif isinstance(val, dict):
                        courses[c_id].update(val)
        save_courses(courses)
        return jsonify({"status": "success", "courses": courses})
    return jsonify(load_courses())


@api_bp.route("/deadlines", methods=["GET", "POST"])
def api_deadlines():
    if request.method == "POST":
        data = request.get_json() or {}
        title = data.get("title", "").strip()
        course = data.get("course", "").strip()
        due_date = data.get("due_date", "").strip()
        if not title or not due_date:
            return jsonify({"status": "error", "message": "Title and due date required"}), 400

        deadlines = load_deadlines(max_completed_age_days=None)
        new_dl = {
            "id": f"dl-{uuid.uuid4().hex[:12]}",
            "title": title,
            "course": course,
            "due_date": due_date,
            "completed": False,
            "completed_at": None,
        }
        deadlines.append(new_dl)
        save_deadlines(deadlines)
        return jsonify({"status": "success", "deadline": new_dl, "deadlines": load_deadlines()})

    include_all = request.args.get("all", "").lower() in ("1", "true")
    retention = None if include_all else getattr(settings, "EVENT_RETENTION_DAYS", 120)
    return jsonify(load_deadlines(max_completed_age_days=retention))


@api_bp.route("/deadlines/<dl_id>/toggle", methods=["POST"])
def api_deadlines_toggle(dl_id):
    dl = toggle_deadline(dl_id)
    if not dl:
        return jsonify({"status": "error", "message": "Deadline not found"}), 404
    return jsonify({"status": "success", "deadline": dl, "deadlines": load_deadlines()})


@api_bp.route("/deadlines/<dl_id>", methods=["DELETE"])
def api_deadlines_delete(dl_id):
    if delete_deadline(dl_id):
        return jsonify({"status": "success", "deadlines": load_deadlines()})
    return jsonify({"status": "error", "message": "Deadline not found"}), 404


@api_bp.route("/config", methods=["GET", "POST"])
def api_config():
    if request.method == "POST":
        data = request.get_json() or {}
        save_config(data)
        cf_handle = data.get("cf_handle", "").strip()
        if cf_handle:
            threading.Thread(target=fetch_cf_user_stats, args=(cf_handle,), daemon=True).start()
        return jsonify({"status": "success", "config": load_config()})
    return jsonify(load_config())


# ==============================================================================
# Daily Ritual Commitments & Streak API
# ==============================================================================
@api_bp.route("/ritual", methods=["GET"])
def api_get_ritual():
    target_date = request.args.get("date")
    data = db_get_ritual_status(target_date)
    return jsonify({"status": "success", **data})


@api_bp.route("/ritual", methods=["POST"])
def api_save_ritual():
    payload = request.get_json(silent=True) or {}
    target_date = payload.get("date")
    math = bool(payload.get("math", False))
    prob = bool(payload.get("prob", False))
    cp = bool(payload.get("cp", False))
    course = bool(payload.get("course", False) or payload.get("os", False))

    updated = db_save_ritual_status(
        target_date=target_date,
        math=math,
        prob=prob,
        cp=cp,
        course=course
    )
    return jsonify({"status": "success", **updated})


