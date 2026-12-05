from flask import Blueprint, render_template, redirect, request, send_from_directory
import os
from datetime import datetime
from backend.models.timetable import DAYS, TIME_SLOTS, get_full_timetable
from backend.services import (
    load_courses,
    load_deadlines,
    get_system_vitals,
    load_config,
    get_contest_data,
    get_cf_stats,
    load_leetcode_cache,
    load_github_cache,
    load_quant_puzzles,
    get_daily_puzzle,
    get_safe_vault_path,
    is_vault_mounted,
    get_vault_dir,
)

from backend.core.timeutil import IST
pages_bp = Blueprint('pages', __name__)


@pages_bp.app_template_filter("format_due")
def format_due(value: str) -> str:
    if not value:
        return ""
    try:
        clean_val = value.replace("Z", "+00:00")
        d = datetime.fromisoformat(clean_val)
        if d.tzinfo is not None:
            d = d.astimezone(IST)
        return d.strftime("%d %b • %I:%M %p")
    except Exception:
        return value

@pages_bp.route("/")
def index():
    """Renders main Kiosk Dashboard with timetable, contests, vitals, and streak."""
    grid = get_full_timetable()
    courses = load_courses()
    deadlines = load_deadlines()
    vitals = get_system_vitals()
    cfg = load_config()

    contest_info = get_contest_data()
    cf_stats = get_cf_stats()

    now_ist = datetime.now(IST)
    server_time_str = now_ist.strftime("%Y-%m-%d %H:%M:%S")

    intern_target = {
        "date": cfg.get("intern_target_date", "2027-08-01T00:00:00+05:30"),
        "title": cfg.get("intern_target_title", "Day-1 IIT Roorkee Intern Season (August 1, 2027)"),
        "compensation": cfg.get("intern_target_compensation", "₹30L PIO • ₹80-90L PPO"),
    }

    # Cross-reference deadlines with contests to flag already scheduled contests (active or completed)
    scheduled_deadline_titles = {
        d.get("title", "").replace("&amp;", "&").strip().lower()
        for d in deadlines
        if d.get("title")
    }
    for c in contest_info.get("contests", []):
        c_name = c.get("name", "").replace("&amp;", "&").strip().lower()
        c["is_scheduled"] = c_name in scheduled_deadline_titles

    return render_template(
        "index.html",
        days=DAYS,
        time_slots=TIME_SLOTS,
        grid=grid,
        courses=courses,
        deadlines=deadlines,
        contests=contest_info["contests"],
        platform_counts=contest_info["platform_counts"],
        cache_info=contest_info["cache_info"],
        cf_stats=cf_stats,
        vitals=vitals,
        server_time=server_time_str,
        intern_target=intern_target,
    )


@pages_bp.route("/profile")
@pages_bp.route("/analytics")
def profile_page():
    """Renders Competitive Programming, LeetCode, and GitHub profile analytics."""
    vitals = get_system_vitals()
    cfg = load_config()
    handle = cfg.get("cf_handle", "garvmehta991")
    handles = cfg.get("handles", {})
    display_name = cfg.get("display_name", "Garv Mehta")
    batch = cfg.get("batch", "25CS2")
    target_role = cfg.get("target_role", "High-Frequency Quantitative Trader & Core Systems Engineer")

    cf_stats = get_cf_stats()
    lc_handle = handles.get("leetcode", handle)
    gh_handle = handles.get("github", handle)

    leetcode_stats = load_leetcode_cache(lc_handle)
    github_stats = load_github_cache(gh_handle)

    intern_target = {
        "date": cfg.get("intern_target_date", "2027-08-01T00:00:00+05:30"),
        "title": cfg.get("intern_target_title", "Day-1 IIT Roorkee Intern Season (August 1, 2027)"),
        "compensation": cfg.get("intern_target_compensation", "₹30L PIO • ₹80-90L PPO"),
    }

    return render_template(
        "profile.html",
        handle=handle,
        profile=cfg,
        cf_stats=cf_stats,
        vitals=vitals,
        intern_target=intern_target,
        leetcode_stats=leetcode_stats,
        github_stats=github_stats,
        handles=handles,
        display_name=display_name,
        batch=batch,
        target_role=target_role,
    )


analytics_page = profile_page


@pages_bp.route("/vault")
def vault_page():
    return redirect("/drive?view=vault", code=302)


@pages_bp.route("/drive")
@pages_bp.route("/storage")
def drive_page():
    """Full-screen Vault and Personal Storage manager."""
    vitals = get_system_vitals()
    view = request.args.get("view", "")
    file_param = request.args.get("file", "")
    drive_mounted = is_vault_mounted()
    vault_dir = get_vault_dir()
    return render_template(
        "vault.html",
        vitals=vitals,
        initial_view=view,
        initial_file=file_param,
        drive_mounted=drive_mounted,
        vault_dir=vault_dir,
    )


@pages_bp.route("/arena")
def arena():
    """Unified Arena view: Focus Timer, Zetamac Math, Typing Speed, and Quant Puzzles."""
    cfg = load_config()
    handle = cfg.get("cf_handle", "garvmehta991")
    puzzles = load_quant_puzzles()
    initial_puzzle = get_daily_puzzle(puzzles) or (puzzles[0] if puzzles else None)
    vitals = get_system_vitals()
    return render_template("arena.html", handle=handle, total_puzzles=len(puzzles), vitals=vitals, initial_puzzle=initial_puzzle)


@pages_bp.route("/puzzles")
@pages_bp.route("/quant")
def puzzles_page():
    """Redirects to Arena puzzles tab."""
    return redirect("/arena#puzzles")


@pages_bp.route("/reference")
@pages_bp.route("/help")
def reference_page():
    """Consolidated reference documentation for protocols, shortcuts, benchmarks, and specs."""
    vitals = get_system_vitals()
    return render_template("reference.html", vitals=vitals, active_nav="reference")


# ==============================================================================
# ==============================================================================
# Raw File Endpoint (Safe User Vault Asset Serving)
# ==============================================================================
@pages_bp.route("/vault/<path:filename>")
def serve_vault_file(filename):
    """Serves raw file from active vault directory safely with SVG containment."""
    if not is_vault_mounted():
        return "Vault drive offline", 503
    target = get_safe_vault_path(filename)
    if not target or not os.path.exists(target) or os.path.isdir(target):
        return "Not found", 404
    directory = os.path.dirname(target)
    name = os.path.basename(target)
    response = send_from_directory(directory, name)
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext in ("html", "htm", "xml", "xhtml", "svg"):
        response.headers["Content-Disposition"] = f'attachment; filename="{name}"'
        response.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
