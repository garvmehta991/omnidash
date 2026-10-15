import ipaddress
import os
from werkzeug.security import generate_password_hash

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Root directory of the project (omnidash)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
SEED_DIR = os.path.join(DATA_DIR, "seed")
RUNTIME_DIR = os.path.join(DATA_DIR, "runtime")

SEED_TYPING_DIR = os.path.join(SEED_DIR, "typing")
RUNTIME_TYPING_DIR = os.path.join(RUNTIME_DIR, "typing")
LEGACY_TYPING_DIR = os.path.join(DATA_DIR, "typing")

USER_VAULT_DIR = os.path.join(PROJECT_ROOT, "user_vault")

# Ensure required base directories exist
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(SEED_DIR, exist_ok=True)
os.makedirs(RUNTIME_DIR, exist_ok=True)
os.makedirs(SEED_TYPING_DIR, exist_ok=True)
os.makedirs(RUNTIME_TYPING_DIR, exist_ok=True)
os.makedirs(USER_VAULT_DIR, exist_ok=True)

# Default to SEED_TYPING_DIR, falling back to legacy typing dir if seed is empty
TYPING_DIR = SEED_TYPING_DIR if os.path.exists(os.path.join(SEED_TYPING_DIR, "snippets.json")) else LEGACY_TYPING_DIR

from backend.core.timeutil import IST

# Private Tailscale + Localhost Networks
ALLOWED_NETWORKS = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("100.64.0.0/10"),        # Tailscale IPv4 CGNAT range
    ipaddress.ip_network("fd7a:115c:a1e0::/48"),  # Tailscale IPv6 ULA range
)


def _resolve_doc_path(filename: str) -> str:
    root_candidate = os.path.join(PROJECT_ROOT, filename)
    if os.path.exists(root_candidate):
        return root_candidate
    return os.path.join(USER_VAULT_DIR, filename)


def _resolve_data_path(rel_path: str, prefer_seed: bool = False) -> str:
    """Resolves data file path between seed and runtime, falling back to legacy data/."""
    primary = os.path.join(SEED_DIR if prefer_seed else RUNTIME_DIR, rel_path)
    if os.path.exists(primary):
        return primary
    legacy = os.path.join(DATA_DIR, rel_path)
    if os.path.exists(legacy):
        return legacy
    return primary


class Settings:
    BASE_DIR = PROJECT_ROOT
    PROJECT_ROOT = PROJECT_ROOT
    DATA_DIR = DATA_DIR
    SEED_DIR = SEED_DIR
    RUNTIME_DIR = RUNTIME_DIR
    USER_VAULT_DIR = USER_VAULT_DIR

    # Runtime mutable state (gitignored)
    DB_FILE = _resolve_data_path("omnidash.db", prefer_seed=False)
    CONFIG_FILE = _resolve_data_path("config.json", prefer_seed=False)
    COURSES_FILE = _resolve_data_path("courses.json", prefer_seed=False)
    DEADLINES_FILE = _resolve_data_path("deadlines.json", prefer_seed=False)
    CF_CACHE_FILE = _resolve_data_path("cf_cache.json", prefer_seed=False)
    LEETCODE_CACHE_FILE = _resolve_data_path("leetcode_cache.json", prefer_seed=False)
    GITHUB_CACHE_FILE = _resolve_data_path("github_cache.json", prefer_seed=False)
    TIMER_SESSIONS_FILE = _resolve_data_path("timer_sessions.json", prefer_seed=False)
    CONTESTS_CACHE_FILE = _resolve_data_path("contests_cache.json", prefer_seed=False)

    # Seed read-only fixtures (version-controlled)
    PUZZLES_FILE = _resolve_data_path("quant_puzzles.json", prefer_seed=True)
    TYPING_DIR = TYPING_DIR
    TYPING_SNIPPETS_FILE = _resolve_data_path(os.path.join("typing", "snippets.json"), prefer_seed=True)
    TYPING_STATS_FILE = _resolve_data_path(os.path.join("typing", "stats.json"), prefer_seed=False)
    ROADMAP_FILE = _resolve_doc_path("HFT_SYSTEMS_PROJECTS_ROADMAP.md")
    CONCEPTS_FILE = _resolve_doc_path("OS_CPP_CORE_CONCEPTS_SYLLABUS.md")
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50 MB max upload guard
    _admin_pw = os.environ.get("OMNIDASH_ADMIN_PASSWORD")
    if not _admin_pw:
        if os.environ.get("FLASK_ENV") == "production" or os.environ.get("OMNIDASH_ENV") == "production":
            raise RuntimeError("OMNIDASH_ADMIN_PASSWORD environment variable must be set in production")
        _admin_pw = "dev-insecure-admin-pass"

    ADMIN_PASSWORD = _admin_pw
    ADMIN_PASSWORD_HASH = generate_password_hash(_admin_pw)
    EVENT_RETENTION_DAYS = int(os.environ.get("OMNIDASH_EVENT_RETENTION_DAYS", "120"))
    ASSET_VERSION = os.environ.get("OMNIDASH_ASSET_VERSION", "2.7")
    IST = IST
    ALLOWED_NETWORKS = ALLOWED_NETWORKS

    # Push notification configuration (optional, via ntfy.sh or self-hosted ntfy)
    NTFY_URL = os.environ.get("OMNIDASH_NTFY_URL", "https://ntfy.sh").rstrip("/")
    NTFY_TOPIC = os.environ.get("OMNIDASH_NTFY_TOPIC", "")
    NOTIFY_ENABLED = bool(os.environ.get("OMNIDASH_NOTIFY_ENABLED", "true").lower() in ("true", "1", "yes"))
    NOTIFY_DEADLINES = bool(os.environ.get("OMNIDASH_NOTIFY_DEADLINES", "true").lower() in ("true", "1", "yes"))
    NOTIFY_CONTESTS = bool(os.environ.get("OMNIDASH_NOTIFY_CONTESTS", "true").lower() in ("true", "1", "yes"))
    NOTIFY_CF_SOLVES = bool(os.environ.get("OMNIDASH_NOTIFY_CF_SOLVES", "true").lower() in ("true", "1", "yes"))
    NOTIFY_ATTENDANCE = bool(os.environ.get("OMNIDASH_NOTIFY_ATTENDANCE", "true").lower() in ("true", "1", "yes"))
    NOTIFY_DIGEST = bool(os.environ.get("OMNIDASH_NOTIFY_DIGEST", "true").lower() in ("true", "1", "yes"))

    # Calendar feed configuration (optional token protection)
    CALENDAR_FEED_TOKEN = os.environ.get("OMNIDASH_CALENDAR_TOKEN", "")

    FEATURES = {
        "typing_db": True,
        "mental_math": True,
        "puzzles": True,
        "drive": True,
        "drive_preview": True,
        "contests": True,
        "gzip_compression": True,
        "push_notifications": True,
        "calendar_feed": True,
        "attendance_tracker": True,
        "weekly_digest": True,
        "quick_capture": True,
    }


settings = Settings()

