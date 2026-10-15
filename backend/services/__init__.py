"""
OmniDash Services Package
Modular, decoupled, and thoroughly tested service layer for Kiosk Dashboard.
"""

from .vitals import get_system_vitals
from .vault import (
    ALLOWED_VAULT_EXTENSIONS,
    get_safe_vault_path,
    format_bytes,
    build_vault_tree,
    create_vault_folder,
    save_vault_upload,
    rename_vault_item,
    delete_vault_item,
    batch_delete_vault_items,
    move_vault_items,
)
from .timer import (
    load_timer_sessions,
    add_timer_session,
    delete_timer_session,
    clear_all_timer_sessions,
    get_timer_summary,
)
from .puzzles import (
    load_quant_puzzles,
    save_quant_puzzles,
    get_daily_puzzle,
    get_random_puzzle,
    get_puzzles_payload,
    get_puzzle_reviews,
    save_puzzle_reviews,
)
from .search import (
    search_fts,
    index_vault_and_puzzles,
    delete_indexed_vault_path,
)
from .config import (


    load_config,
    save_config,
    load_courses,
    save_courses,
    load_deadlines,
    save_deadlines,
    toggle_deadline,
    delete_deadline,
)
from .codeforces import (


    load_cf_cache,
    save_cf_cache,
    get_cf_stats,
    fetch_cf_user_stats,
    load_leetcode_cache,
    fetch_leetcode_stats,
    load_github_cache,
    fetch_github_stats,
    start_cf_watcher,
    stop_cf_watcher,
    cf_lock,
    cf_cache,
)
from .contests import (
    format_duration,
    refresh_contests,
    get_contest_data,
    start_contest_watcher,
    stop_contest_watcher,
)
from .watchers import (
    start_watchers,
    stop_watchers,
    are_watchers_running,
)
from .typing import (
    load_typing_snippets,
    add_typing_snippet,
    verify_typing_admin_password,
    load_typing_stats,
    save_typing_stats,
)
from .db import (
    db_conn,
    init_db,
    db_get_ritual_status,
    db_save_ritual_status,
    db_get_ritual_history,
    db_calculate_ritual_streak,
    is_deadline_within_retention,
)
from .calendar import generate_calendar_ics
from .attendance import (
    calculate_attendance_stats,
    get_attendance_summary,
    log_attendance,
    toggle_attendance,
    delete_attendance,
    check_attendance_and_notify,
    update_course_baseline,
)
from .digest import (
    compile_weekly_digest,
    format_digest_message,
    send_weekly_digest,
)
from .capture import (
    parse_and_capture,
    append_vault_quick_note,
)
from .notify import (
    send_notification,
    is_notify_enabled,
    notify_deadline_if_due,
    check_all_deadlines,
    notify_contest_if_soon,
    check_contests,
    notify_cf_solve,
    check_cf_solves,
    reset_dedupe_cache,
)

__all__ = [
    "send_notification",
    "is_notify_enabled",
    "notify_deadline_if_due",
    "check_all_deadlines",
    "notify_contest_if_soon",
    "check_contests",
    "notify_cf_solve",
    "check_cf_solves",
    "reset_dedupe_cache",
    "is_deadline_within_retention",
    "get_system_vitals",
    "ALLOWED_VAULT_EXTENSIONS",
    "get_safe_vault_path",
    "format_bytes",
    "build_vault_tree",
    "create_vault_folder",
    "save_vault_upload",
    "rename_vault_item",
    "delete_vault_item",
    "batch_delete_vault_items",
    "move_vault_items",
    "load_timer_sessions",
    "add_timer_session",
    "delete_timer_session",
    "clear_all_timer_sessions",
    "get_timer_summary",
    "load_quant_puzzles",
    "save_quant_puzzles",
    "get_daily_puzzle",
    "get_random_puzzle",
    "get_puzzles_payload",
    "load_config",
    "save_config",
    "load_courses",
    "save_courses",
    "load_deadlines",
    "save_deadlines",
    "toggle_deadline",
    "delete_deadline",
    "load_cf_cache",
    "save_cf_cache",
    "get_cf_stats",
    "fetch_cf_user_stats",
    "load_leetcode_cache",
    "fetch_leetcode_stats",
    "load_github_cache",
    "fetch_github_stats",
    "start_cf_watcher",
    "stop_cf_watcher",
    "cf_lock",
    "cf_cache",
    "format_duration",
    "refresh_contests",
    "get_contest_data",
    "start_contest_watcher",
    "stop_contest_watcher",
    "start_watchers",
    "stop_watchers",
    "are_watchers_running",
    "load_typing_snippets",
    "add_typing_snippet",
    "verify_typing_admin_password",
    "load_typing_stats",
    "save_typing_stats",
    "db_conn",
    "init_db",
    "db_get_ritual_status",
    "db_save_ritual_status",
    "db_get_ritual_history",
    "db_calculate_ritual_streak",
    "get_puzzle_reviews",
    "save_puzzle_reviews",
    "search_fts",
    "index_vault_and_puzzles",
    "delete_indexed_vault_path",
    "generate_calendar_ics",
    "calculate_attendance_stats",
    "get_attendance_summary",
    "log_attendance",
    "toggle_attendance",
    "delete_attendance",
    "check_attendance_and_notify",
    "update_course_baseline",
    "compile_weekly_digest",
    "format_digest_message",
    "send_weekly_digest",
    "parse_and_capture",
    "append_vault_quick_note",
]

