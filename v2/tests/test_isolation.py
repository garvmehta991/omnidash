"""
Isolation invariants test suite for OmniDash v2.

Verifies that:
- Default v2 config resolves under `/home/insan/omnidash/v2/data` (never `data/runtime/`).
- Active pytest runs isolate all runtime paths, vaults, logs, and DBs into temp dirs.
- `typing.save_typing_stats` never mutates `data/seed/typing/stats.json`.
- `.env` precedence respects `os.environ` and explicit empty `""` fails closed.
- Lifespan watchers stay disabled under `PYTEST_CURRENT_TEST` or `OMNIDASH_DISABLE_WATCHERS=1`.
"""

from __future__ import annotations

import os
from pathlib import Path

from v2.backend.core import config as config_mod
from v2.backend.core.config import PROJECT_ROOT, V1_SEED_DIR, get_settings, settings
from v2.backend.core.logging_config import get_log_file, setup_logging
from v2.backend.core.storage import vault_supervisor
from v2.backend.main import _watchers_disabled
from v2.backend.services.typing import load_typing_stats, save_typing_stats


def test_default_data_dir_points_to_v2_data_not_v1_runtime(monkeypatch, tmp_path):
    empty_env = tmp_path / "empty.env"
    empty_env.write_text("", encoding="utf-8")
    monkeypatch.setenv("OMNIDASH_V2_ENV_FILE", str(empty_env))
    monkeypatch.delenv("OMNIDASH_V2_DATA_DIR", raising=False)
    monkeypatch.delenv("OMNIDASH_DB_PATH", raising=False)

    fresh = get_settings()
    expected_v2_data = (PROJECT_ROOT / "v2" / "data").resolve()
    v1_runtime = (PROJECT_ROOT / "data" / "runtime").resolve()

    assert fresh.DATA_DIR == expected_v2_data
    assert fresh.RUNTIME_DIR == expected_v2_data / "runtime"
    assert fresh.DB_PATH == expected_v2_data / "runtime" / "omnidash.db"
    assert not str(fresh.RUNTIME_DIR).startswith(str(v1_runtime))
    assert not str(fresh.CONFIG_FILE).startswith(str(v1_runtime))
    assert not str(fresh.CONTESTS_CACHE_FILE).startswith(str(v1_runtime))
    assert not str(fresh.MATH_MASTERY_FILE).startswith(str(v1_runtime))
    assert not str(fresh.TYPING_STATS_FILE).startswith(str(v1_runtime))


def test_resolve_data_path_never_falls_back_to_v1_runtime(tmp_path):
    v2_data = tmp_path / "isolated_v2_data"
    runtime_cfg = config_mod.resolve_data_path("config.json", prefer_seed=False, data_dir=v2_data)
    assert Path(runtime_cfg) == (v2_data / "runtime" / "config.json").resolve()

    # Seed lookup may fall back read-only to V1_SEED_DIR when absent from v2 seed dir
    seed_puzzles = config_mod.resolve_data_path("quant_puzzles.json", prefer_seed=True, data_dir=v2_data)
    if (V1_SEED_DIR / "quant_puzzles.json").exists():
        assert Path(seed_puzzles) == V1_SEED_DIR / "quant_puzzles.json"
    else:
        assert Path(seed_puzzles) == (v2_data / "seed" / "quant_puzzles.json").resolve()


def test_env_file_precedence_and_explicit_empty_fail_closed(monkeypatch, tmp_path):
    custom_env = tmp_path / "custom.env"
    custom_env.write_text(
        "OMNIDASH_ADMIN_PASSWORD=from-env-file\n"
        "OMNIDASH_CALENDAR_TOKEN=cal-from-file\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("OMNIDASH_V2_ENV_FILE", str(custom_env))
    monkeypatch.delenv("OMNIDASH_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("OMNIDASH_CALENDAR_TOKEN", raising=False)

    s1 = get_settings()
    assert s1.ADMIN_PASSWORD == "from-env-file"
    assert s1.CALENDAR_FEED_TOKEN == "cal-from-file"

    # os.environ wins over .env
    monkeypatch.setenv("OMNIDASH_ADMIN_PASSWORD", "from-os-environ")
    assert get_settings().ADMIN_PASSWORD == "from-os-environ"

    # Explicit empty "" in os.environ does NOT fall back to .env
    monkeypatch.setenv("OMNIDASH_CALENDAR_TOKEN", "")
    assert get_settings().CALENDAR_FEED_TOKEN == ""

    # Explicit empty OMNIDASH_V2_ENV_FILE="" disables .env loading (fails closed)
    monkeypatch.setenv("OMNIDASH_V2_ENV_FILE", "")
    monkeypatch.delenv("OMNIDASH_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("OMNIDASH_CALENDAR_TOKEN", raising=False)
    s2 = get_settings()
    assert s2.ADMIN_PASSWORD == config_mod.DEFAULT_ADMIN_PASSWORD
    assert s2.CALENDAR_FEED_TOKEN == ""


def test_pytest_session_isolation_paths_never_point_to_live_v1():
    v1_data = (PROJECT_ROOT / "data").resolve()
    v1_vault = (PROJECT_ROOT / "user_vault").resolve()
    v1_log = (PROJECT_ROOT / "app_server.log").resolve()
    ext_real = Path("/run/media/insan/Server1/omnidash/vault")

    assert not Path(settings.DATA_DIR).resolve().is_relative_to(v1_data)
    assert not Path(settings.RUNTIME_DIR).resolve().is_relative_to(v1_data)
    assert not Path(settings.DB_PATH).resolve().is_relative_to(v1_data)
    assert not Path(settings.USER_VAULT_DIR).resolve().is_relative_to(v1_vault)
    assert not Path(settings.VAULT_DIR).resolve().is_relative_to(v1_vault)
    assert not Path(settings.EXTERNAL_VAULT_DIR).resolve().is_relative_to(ext_real)
    assert Path(settings.LOG_FILE).resolve() != v1_log
    assert not vault_supervisor.local_path.resolve().is_relative_to(v1_vault)
    assert not vault_supervisor.ext_path.resolve().is_relative_to(ext_real)

    db_url = os.environ.get("OMNIDASH_V2_DATABASE_URL", "")
    assert "omnidash_test" in db_url
    assert "omnidash_v2" not in db_url


def test_typing_stats_write_never_touches_seed_stats(tmp_path, monkeypatch):
    seed_stats = V1_SEED_DIR / "typing" / "stats.json"
    before_bytes = seed_stats.read_bytes() if seed_stats.exists() else None

    v2_data = tmp_path / "typing_iso_data"
    monkeypatch.setenv("OMNIDASH_V2_DATA_DIR", str(v2_data))

    from v2.backend.services.db import db_get_app_state

    saved = save_typing_stats({"runs": 99, "bestWpm": 142, "completedIds": ["binpow"]})
    assert saved["runs"] == 99
    assert load_typing_stats()["bestWpm"] == 142

    pg_stats = db_get_app_state("typing_stats", default={})
    assert pg_stats.get("runs") == 99
    assert pg_stats.get("bestWpm") == 142

    legacy_file = v2_data / "runtime" / "typing" / "stats.json"
    assert not legacy_file.exists()

    if before_bytes is not None:
        assert seed_stats.read_bytes() == before_bytes


def test_logging_writes_to_isolated_log_file_only(tmp_path, monkeypatch):
    v2_data = tmp_path / "log_iso"
    monkeypatch.setenv("OMNIDASH_V2_DATA_DIR", str(v2_data))
    monkeypatch.delenv("OMNIDASH_LOG_FILE", raising=False)

    setup_logging()
    assert Path(get_log_file()).resolve() == (v2_data / "app_server.log").resolve()
    assert Path(get_log_file()).exists()


def test_lifespan_watchers_disabled_guard(monkeypatch):
    assert _watchers_disabled() is True
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setenv("OMNIDASH_DISABLE_WATCHERS", "1")
    assert _watchers_disabled() is True
    monkeypatch.setenv("OMNIDASH_DISABLE_WATCHERS", "0")
    assert _watchers_disabled() is False
