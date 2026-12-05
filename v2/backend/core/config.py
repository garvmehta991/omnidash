"""
OmniDash v2 Configuration and Path Resolution.
Supports dynamic environment + `.env` resolution (`OMNIDASH_V2_ENV_FILE` or `v2/.env`),
strict v1/v2 data isolation (`OMNIDASH_V2_DATA_DIR`), and security perimeter settings.
"""

from __future__ import annotations

from functools import lru_cache
import ipaddress
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from dotenv import dotenv_values
from werkzeug.security import generate_password_hash

from v2.backend.core.timeutil import IST

logger = logging.getLogger("omnidash.v2.config")

# Repository root (/home/insan/omnidash) and v2 root (/home/insan/omnidash/v2)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
V2_ROOT = PROJECT_ROOT / "v2"
BASE_DIR = str(PROJECT_ROOT)

# Read-only fallback directory for version-controlled v1 seed fixtures only.
V1_SEED_DIR = PROJECT_ROOT / "data" / "seed"

DEFAULT_ADMIN_PASSWORD = "dev-insecure-admin-pass"

DEFAULT_ALLOWED_NETWORKS: Tuple[ipaddress._BaseNetwork, ...] = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("100.64.0.0/10"),        # Tailscale IPv4 CGNAT
    ipaddress.ip_network("fd7a:115c:a1e0::/48"),  # Tailscale IPv6 ULA
)
ALLOWED_NETWORKS = DEFAULT_ALLOWED_NETWORKS

ALLOWED_VAULT_EXTENSIONS: Set[str] = {
    "md", "markdown", "txt", "pdf", "cpp", "hpp", "h", "c", "py", "json", "csv", "log",
    "png", "jpg", "jpeg", "gif", "webp", "svg",
}


@lru_cache(maxsize=8)
def _hash_password(raw_password: str) -> str:
    return generate_password_hash(raw_password)


def _resolve_env_file() -> Optional[Path]:
    """Return configured `.env` file path; explicit empty OMNIDASH_V2_ENV_FILE fails closed."""
    if "OMNIDASH_V2_ENV_FILE" in os.environ:
        raw = os.environ["OMNIDASH_V2_ENV_FILE"].strip()
        return Path(raw) if raw else None
    return V2_ROOT / ".env"


def _load_env_file_values() -> Dict[str, Optional[str]]:
    env_path = _resolve_env_file()
    if env_path is None or not env_path.is_file():
        return {}
    return dict(dotenv_values(env_path))


def _get_env(
    key: str,
    env_values: Optional[Dict[str, Optional[str]]] = None,
    default: str = "",
) -> str:
    """Resolve config key with `os.environ` precedence; explicit `""` in os.environ does NOT fall back."""
    if key in os.environ:
        return os.environ[key]
    values = _load_env_file_values() if env_values is None else env_values
    if key in values and values[key] is not None:
        return str(values[key])
    return default


def _parse_bool(raw: str, default: bool = True) -> bool:
    cleaned = (raw or "").strip().lower()
    if not cleaned:
        return default
    return cleaned in ("true", "1", "yes", "on")


def _parse_csv(raw: str) -> List[str]:
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def _resolve_data_dir(env_values: Optional[Dict[str, Optional[str]]] = None) -> Path:
    raw = _get_env("OMNIDASH_V2_DATA_DIR", env_values, "").strip()
    return Path(raw).resolve() if raw else (V2_ROOT / "data").resolve()


def resolve_data_path(
    rel_path: str,
    prefer_seed: bool = False,
    *,
    data_dir: Optional[Path] = None,
) -> str:
    """
    Resolve runtime or seed file path strictly isolated from v1 `data/runtime/`.
    - Runtime files (`prefer_seed=False`) always resolve under `<DATA_DIR>/runtime/`.
    - Seed files (`prefer_seed=True`) check `<DATA_DIR>/seed/` first, then read-only `V1_SEED_DIR`.
    """
    base_data = (data_dir or _resolve_data_dir()).resolve()
    runtime_dir = base_data / "runtime"
    seed_dir = base_data / "seed"

    if prefer_seed:
        primary = seed_dir / rel_path
        if primary.exists():
            return str(primary)
        v1_seed = V1_SEED_DIR / rel_path
        if v1_seed.exists():
            return str(v1_seed)
        return str(primary)

    return str(runtime_dir / rel_path)


def _parse_allowed_networks(env_values: Dict[str, Optional[str]]) -> Tuple[ipaddress._BaseNetwork, ...]:
    extra_raw = (
        _get_env("OMNIDASH_ALLOWED_CIDRS", env_values, "").strip()
        or _get_env("OMNIDASH_EXTRA_ALLOWED_CIDRS", env_values, "").strip()
    )
    if not extra_raw:
        return DEFAULT_ALLOWED_NETWORKS
    extra: List[ipaddress._BaseNetwork] = []
    for part in _parse_csv(extra_raw):
        try:
            extra.append(ipaddress.ip_network(part, strict=False))
        except ValueError:
            logger.warning("Ignoring invalid CIDR in OMNIDASH_ALLOWED_CIDRS: %r", part)
    return DEFAULT_ALLOWED_NETWORKS + tuple(extra)


def _parse_cors_origins(env_values: Dict[str, Optional[str]]) -> List[str]:
    raw = (
        _get_env("OMNIDASH_ALLOWED_ORIGINS", env_values, "").strip()
        or _get_env("OMNIDASH_CORS_ORIGINS", env_values, "").strip()
    )
    return [origin.rstrip("/") for origin in _parse_csv(raw)]


class Settings:
    """Dynamic snapshot of OmniDash v2 runtime configuration."""

    PROJECT_ROOT: Path = PROJECT_ROOT
    V2_ROOT: Path = V2_ROOT
    BASE_DIR: str = str(PROJECT_ROOT)
    V1_SEED_DIR: Path = V1_SEED_DIR
    IST = IST
    ALLOWED_VAULT_EXTENSIONS: Set[str] = ALLOWED_VAULT_EXTENSIONS

    def __init__(self) -> None:
        env_values = _load_env_file_values()

        self.ENV_MODE: str = (
            _get_env("OMNIDASH_V2_ENV", env_values, "").strip()
            or _get_env("OMNIDASH_ENV", env_values, "").strip()
            or _get_env("FLASK_ENV", env_values, "").strip()
        ).lower()

        self.DATA_DIR: Path = _resolve_data_dir(env_values)
        self.SEED_DIR: Path = self.DATA_DIR / "seed"
        self.RUNTIME_DIR: Path = self.DATA_DIR / "runtime"

        self.SEED_TYPING_DIR: str = str(self.SEED_DIR / "typing")
        self.RUNTIME_TYPING_DIR: str = str(self.RUNTIME_DIR / "typing")
        self.LEGACY_TYPING_DIR: str = str(self.DATA_DIR / "typing")

        if (self.SEED_DIR / "typing" / "snippets.json").exists():
            self.TYPING_DIR: str = self.SEED_TYPING_DIR
        elif (V1_SEED_DIR / "typing" / "snippets.json").exists():
            self.TYPING_DIR = str(V1_SEED_DIR / "typing")
        else:
            self.TYPING_DIR = self.RUNTIME_TYPING_DIR

        raw_user_vault = _get_env("OMNIDASH_USER_VAULT_DIR", env_values, "").strip()
        self.USER_VAULT_DIR: Path = (
            Path(raw_user_vault).resolve() if raw_user_vault else (PROJECT_ROOT / "user_vault")
        )

        raw_vault = _get_env("OMNIDASH_VAULT_DIR", env_values, "").strip()
        self.VAULT_DIR: Path = Path(raw_vault).resolve() if raw_vault else self.USER_VAULT_DIR

        raw_ext_vault = _get_env("OMNIDASH_EXTERNAL_VAULT_DIR", env_values, "").strip()
        self.EXTERNAL_VAULT_DIR: Path = (
            Path(raw_ext_vault).resolve()
            if raw_ext_vault
            else Path("/run/media/insan/Server1/omnidash/vault")
        )

        raw_db = _get_env("OMNIDASH_DB_PATH", env_values, "").strip()
        self.DB_PATH: Path = (
            Path(raw_db).resolve() if raw_db else (self.RUNTIME_DIR / "omnidash.db")
        )
        self.DB_FILE: str = str(self.DB_PATH)

        raw_log = _get_env("OMNIDASH_LOG_FILE", env_values, "").strip()
        self.LOG_FILE: str = str(Path(raw_log).resolve()) if raw_log else str(self.DATA_DIR / "app_server.log")

        self.CONFIG_FILE: str = resolve_data_path("config.json", prefer_seed=False, data_dir=self.DATA_DIR)
        self.COURSES_FILE: str = resolve_data_path("courses.json", prefer_seed=False, data_dir=self.DATA_DIR)
        self.DEADLINES_FILE: str = resolve_data_path("deadlines.json", prefer_seed=False, data_dir=self.DATA_DIR)
        self.CF_CACHE_FILE: str = resolve_data_path("cf_cache.json", prefer_seed=False, data_dir=self.DATA_DIR)
        self.LEETCODE_CACHE_FILE: str = resolve_data_path("leetcode_cache.json", prefer_seed=False, data_dir=self.DATA_DIR)
        self.GITHUB_CACHE_FILE: str = resolve_data_path("github_cache.json", prefer_seed=False, data_dir=self.DATA_DIR)
        self.TIMER_SESSIONS_FILE: str = resolve_data_path("timer_sessions.json", prefer_seed=False, data_dir=self.DATA_DIR)
        self.CONTESTS_CACHE_FILE: str = resolve_data_path("contests_cache.json", prefer_seed=False, data_dir=self.DATA_DIR)

        self.PUZZLES_FILE: str = resolve_data_path("quant_puzzles.json", prefer_seed=True, data_dir=self.DATA_DIR)
        self.CURATED_QUOTES_FILE: str = resolve_data_path("curated_quotes.json", prefer_seed=True, data_dir=self.DATA_DIR)
        self.MATH_MASTERY_FILE: str = resolve_data_path("math_mastery.json", prefer_seed=False, data_dir=self.DATA_DIR)
        self.TYPING_SNIPPETS_FILE: str = resolve_data_path(
            os.path.join("typing", "snippets.json"), prefer_seed=True, data_dir=self.DATA_DIR
        )
        self.TYPING_STATS_FILE: str = resolve_data_path(
            os.path.join("typing", "stats.json"), prefer_seed=False, data_dir=self.DATA_DIR
        )

        raw_max_len = _get_env("OMNIDASH_MAX_CONTENT_LENGTH", env_values, "").strip()
        self.MAX_CONTENT_LENGTH: int = int(raw_max_len) if raw_max_len else 50 * 1024 * 1024

        raw_pw = _get_env("OMNIDASH_ADMIN_PASSWORD", env_values, "")
        if self.ENV_MODE == "production" and (
            not raw_pw.strip() or raw_pw.strip() == DEFAULT_ADMIN_PASSWORD
        ):
            raise RuntimeError(
                "OMNIDASH_ADMIN_PASSWORD must be set to a secure non-default value in production"
            )
        if not raw_pw.strip():
            raw_pw = DEFAULT_ADMIN_PASSWORD

        self.ADMIN_PASSWORD: str = raw_pw
        self.ADMIN_PASSWORD_HASH: str = _hash_password(raw_pw)

        raw_cal = _get_env("OMNIDASH_CALENDAR_TOKEN", env_values, "")
        if not raw_cal and "OMNIDASH_CALENDAR_TOKEN" not in os.environ:
            raw_cal = _get_env("CALENDAR_FEED_TOKEN", env_values, "")
        self.CALENDAR_FEED_TOKEN: str = raw_cal.strip()

        self.ALLOWED_NETWORKS: Tuple[ipaddress._BaseNetwork, ...] = _parse_allowed_networks(env_values)
        self.CORS_ALLOWED_ORIGINS: List[str] = _parse_cors_origins(env_values)

        raw_ret = _get_env("OMNIDASH_EVENT_RETENTION_DAYS", env_values, "120").strip()
        self.EVENT_RETENTION_DAYS: int = int(raw_ret) if raw_ret else 120
        self.ASSET_VERSION: str = (_get_env("OMNIDASH_ASSET_VERSION", env_values, "2.0-spartan") or "2.0-spartan").strip()

        # Push notification configuration (parity with v1)
        self.NTFY_URL: str = (_get_env("OMNIDASH_NTFY_URL", env_values, "https://ntfy.sh") or "https://ntfy.sh").strip().rstrip("/")
        self.NTFY_TOPIC: str = _get_env("OMNIDASH_NTFY_TOPIC", env_values, "").strip()
        self.NOTIFY_ENABLED: bool = _parse_bool(_get_env("OMNIDASH_NOTIFY_ENABLED", env_values, "true"), True)
        self.NOTIFY_DEADLINES: bool = _parse_bool(_get_env("OMNIDASH_NOTIFY_DEADLINES", env_values, "true"), True)
        self.NOTIFY_CONTESTS: bool = _parse_bool(_get_env("OMNIDASH_NOTIFY_CONTESTS", env_values, "true"), True)
        self.NOTIFY_CF_SOLVES: bool = _parse_bool(_get_env("OMNIDASH_NOTIFY_CF_SOLVES", env_values, "true"), True)
        self.NOTIFY_ATTENDANCE: bool = _parse_bool(_get_env("OMNIDASH_NOTIFY_ATTENDANCE", env_values, "true"), True)
        self.NOTIFY_DIGEST: bool = _parse_bool(_get_env("OMNIDASH_NOTIFY_DIGEST", env_values, "true"), True)


def get_settings() -> Settings:
    """Return dynamically resolved Settings from current `os.environ` and `.env`."""
    return Settings()


class _SettingsProxy:
    """
    Dynamic proxy over `get_settings()` that preserves `monkeypatch.setattr(settings, ...)`
    overrides while ensuring env var changes take effect immediately without stale freezes.
    """

    def __init__(self) -> None:
        object.__setattr__(self, "_overrides", {})

    def clear_overrides(self) -> None:
        object.__getattribute__(self, "_overrides").clear()

    def reset_settings(self) -> None:
        self.clear_overrides()

    def __getattr__(self, name: str) -> Any:
        overrides: Dict[str, Any] = object.__getattribute__(self, "_overrides")
        if name in overrides:
            return overrides[name]
        return getattr(get_settings(), name)

    def __setattr__(self, name: str, value: Any) -> None:
        overrides: Dict[str, Any] = object.__getattribute__(self, "_overrides")
        overrides[name] = value

    def __delattr__(self, name: str) -> None:
        overrides: Dict[str, Any] = object.__getattribute__(self, "_overrides")
        if name in overrides:
            del overrides[name]
        else:
            raise AttributeError(name)


settings = _SettingsProxy()


def clear_overrides() -> None:
    """Clear any explicit test overrides on the module `settings` proxy."""
    settings.clear_overrides()


def reset_settings() -> None:
    """Reset any explicit test overrides on the module `settings` proxy."""
    settings.clear_overrides()


_DYNAMIC_MODULE_ATTRS = {
    "DATA_DIR",
    "SEED_DIR",
    "RUNTIME_DIR",
    "USER_VAULT_DIR",
    "VAULT_DIR",
    "EXTERNAL_VAULT_DIR",
    "DB_PATH",
    "DB_FILE",
    "LOG_FILE",
    "SEED_TYPING_DIR",
    "RUNTIME_TYPING_DIR",
    "LEGACY_TYPING_DIR",
    "TYPING_DIR",
    "ALLOWED_NETWORKS",
    "CORS_ALLOWED_ORIGINS",
    "MAX_CONTENT_LENGTH",
    "ADMIN_PASSWORD",
    "ADMIN_PASSWORD_HASH",
    "CALENDAR_FEED_TOKEN",
}


def __getattr__(name: str) -> Any:
    if name in _DYNAMIC_MODULE_ATTRS:
        return getattr(settings, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
