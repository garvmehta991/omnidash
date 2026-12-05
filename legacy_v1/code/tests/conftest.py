"""
Pytest configuration and isolation fixtures for OmniDash v1.
Establishes isolated temporary paths in `pytest_configure` BEFORE test collection
so module-level imports (e.g. `from wsgi import app`) never touch live `data/` or `user_vault/`.
"""

from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _copy_seed_typing_files(src_dir: str, dst_dir: str) -> None:
    if not src_dir or not os.path.isdir(src_dir):
        return
    for fname in os.listdir(src_dir):
        if fname.endswith(".json") and fname != "stats.json":
            shutil.copy2(os.path.join(src_dir, fname), os.path.join(dst_dir, fname))


def pytest_configure(config: pytest.Config) -> None:
    temp_dir = tempfile.mkdtemp(prefix="omnidash_test_env_")
    test_db = os.path.join(temp_dir, "test_omnidash.db")
    test_typing_dir = os.path.join(temp_dir, "typing")
    test_vault = os.path.join(temp_dir, "user_vault")
    os.makedirs(test_typing_dir, exist_ok=True)
    os.makedirs(test_vault, exist_ok=True)

    prior_env = {
        "OMNIDASH_VAULT_DIR": os.environ.get("OMNIDASH_VAULT_DIR"),
        "OMNIDASH_DISABLE_DRIVE_SCAN": os.environ.get("OMNIDASH_DISABLE_DRIVE_SCAN"),
    }
    os.environ["OMNIDASH_VAULT_DIR"] = test_vault
    os.environ["OMNIDASH_DISABLE_DRIVE_SCAN"] = "1"

    from backend.core.config import settings

    _copy_seed_typing_files(settings.TYPING_DIR, test_typing_dir)

    settings.DB_FILE = test_db
    settings.RUNTIME_DIR = temp_dir
    settings.CONFIG_FILE = os.path.join(temp_dir, "test_config.json")
    settings.COURSES_FILE = os.path.join(temp_dir, "test_courses.json")
    settings.DEADLINES_FILE = os.path.join(temp_dir, "test_deadlines.json")
    settings.TIMER_SESSIONS_FILE = os.path.join(temp_dir, "test_timer_sessions.json")
    settings.CF_CACHE_FILE = os.path.join(temp_dir, "test_cf_cache.json")
    settings.LEETCODE_CACHE_FILE = os.path.join(temp_dir, "test_leetcode_cache.json")
    settings.GITHUB_CACHE_FILE = os.path.join(temp_dir, "test_github_cache.json")
    settings.CONTESTS_CACHE_FILE = os.path.join(temp_dir, "test_contests_cache.json")
    settings.TYPING_DIR = test_typing_dir
    settings.TYPING_SNIPPETS_FILE = os.path.join(test_typing_dir, "snippets.json")
    settings.TYPING_STATS_FILE = os.path.join(test_typing_dir, "stats.json")
    settings.SEED_TYPING_DIR = test_typing_dir
    settings.MATH_MASTERY_FILE = os.path.join(temp_dir, "test_math_mastery.json")
    settings.USER_VAULT_DIR = test_vault
    settings.VAULT_DIR = test_vault
    settings.LOG_FILE = os.path.join(temp_dir, "app_server.log")

    from backend.core import logging_config
    from backend.services.db import db_checkpoint

    logging_config.LOG_FILE = settings.LOG_FILE
    atexit.unregister(db_checkpoint)

    config._omnidash_v1_isolation = {  # type: ignore[attr-defined]
        "temp_dir": temp_dir,
        "prior_env": prior_env,
    }


def pytest_unconfigure(config: pytest.Config) -> None:
    state: Dict[str, Any] = getattr(config, "_omnidash_v1_isolation", None) or {}
    if not state:
        return

    if "backend.services.db" in sys.modules:
        db_mod = sys.modules["backend.services.db"]
        if hasattr(db_mod, "db_checkpoint"):
            atexit.unregister(db_mod.db_checkpoint)

    for key, val in state.get("prior_env", {}).items():
        if val is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = val

    temp_dir = state.get("temp_dir")
    if temp_dir:
        shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture(scope="session", autouse=True)
def isolated_test_environment():
    from backend.services.db import db_checkpoint, init_db
    from backend.services.watchers import stop_watchers

    atexit.unregister(db_checkpoint)
    init_db(force=True)

    # Stub outbound network refreshers to prevent detached threads and external HTTP calls
    patched: List[Tuple[Any, str, Any]] = []

    def _stub(module: Any, attr: str, replacement: Any) -> None:
        if hasattr(module, attr):
            patched.append((module, attr, getattr(module, attr)))
            setattr(module, attr, replacement)

    def _noop(*args: Any, **kwargs: Any) -> None:
        return None

    def _noop_none(*args: Any, **kwargs: Any) -> None:
        return None

    import backend.services.codeforces as cf_svc
    import backend.services.contests as contests_svc
    import backend.services.quote as quote_svc

    _stub(cf_svc, "fetch_cf_user_stats", _noop)
    _stub(cf_svc, "fetch_leetcode_stats", _noop)
    _stub(cf_svc, "fetch_github_stats", _noop)
    _stub(contests_svc, "refresh_contests", _noop)
    _stub(quote_svc, "fetch_online_quote", _noop_none)

    try:
        import api.v1.routes.profiles as profiles_routes
        _stub(profiles_routes, "fetch_cf_user_stats", _noop)
        _stub(profiles_routes, "fetch_leetcode_stats", _noop)
        _stub(profiles_routes, "fetch_github_stats", _noop)
    except Exception:
        pass

    try:
        import api.v1.routes.config as config_routes
        _stub(config_routes, "fetch_cf_user_stats", _noop)
    except Exception:
        pass

    yield

    try:
        stop_watchers()
    except Exception:
        pass

    for mod, attr, orig in reversed(patched):
        setattr(mod, attr, orig)
