"""
Pytest configuration and strict isolation harness for OmniDash v2.

Sets isolated temporary paths and `omnidash_test` DB URL in `pytest_configure`
BEFORE any `v2.backend.*` collection-time imports run, while keeping top-level
imports lightweight so `v2/tests/e2e` remains cleanly compatible.
"""

from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

from dotenv import dotenv_values
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

V2_ENV_FILE = PROJECT_ROOT / "v2" / ".env"


def _resolve_test_db_url() -> str:
    url = os.environ.get("OMNIDASH_TEST_DATABASE_URL", "").strip()
    if not url and V2_ENV_FILE.is_file():
        url = (dotenv_values(V2_ENV_FILE).get("OMNIDASH_TEST_DATABASE_URL") or "").strip()
    assert url, "OMNIDASH_TEST_DATABASE_URL must be configured for v2 tests"
    assert "omnidash_test" in url and "omnidash_v2" not in url, (
        f"Refusing to run v2 tests against non-test DB URL: {url!r}"
    )
    return url


def _copy_seed_typing_files(dst_dir: Path) -> None:
    src_dir = PROJECT_ROOT / "data" / "seed" / "typing"
    if not src_dir.is_dir():
        return
    for entry in src_dir.iterdir():
        if entry.is_file() and entry.suffix == ".json" and entry.name != "stats.json":
            shutil.copy2(entry, dst_dir / entry.name)


def pytest_configure(config: pytest.Config) -> None:
    test_db_url = _resolve_test_db_url()

    tmp_root = Path(tempfile.mkdtemp(prefix="omnidash_v2_test_"))
    data_dir = tmp_root / "v2_data"
    seed_typing_dir = data_dir / "seed" / "typing"
    runtime_dir = data_dir / "runtime"
    local_vault = tmp_root / "local_vault"
    ext_vault = tmp_root / "ext_vault"

    seed_typing_dir.mkdir(parents=True, exist_ok=True)
    runtime_dir.mkdir(parents=True, exist_ok=True)
    local_vault.mkdir(parents=True, exist_ok=True)
    ext_vault.mkdir(parents=True, exist_ok=True)
    (ext_vault / ".omnidash_vault").write_text("test-sentinel\n", encoding="utf-8")
    _copy_seed_typing_files(seed_typing_dir)

    env_updates = {
        "OMNIDASH_V2_DATABASE_URL": test_db_url,
        "OMNIDASH_TEST_DATABASE_URL": test_db_url,
        "OMNIDASH_V2_DATA_DIR": str(data_dir),
        "OMNIDASH_DB_PATH": str(runtime_dir / "test_omnidash.db"),
        "OMNIDASH_VAULT_DIR": str(ext_vault),
        "OMNIDASH_EXTERNAL_VAULT_DIR": str(ext_vault),
        "OMNIDASH_USER_VAULT_DIR": str(local_vault),
        "OMNIDASH_LOG_FILE": str(data_dir / "app_server.log"),
        "OMNIDASH_DISABLE_WATCHERS": "1",
        "OMNIDASH_DISABLE_DRIVE_SCAN": "1",
    }

    prior_env: Dict[str, Any] = {}
    for key, value in env_updates.items():
        prior_env[key] = os.environ.get(key)
        os.environ[key] = value

    config._omnidash_v2_isolation = {  # type: ignore[attr-defined]
        "tmp_root": tmp_root,
        "prior_env": prior_env,
    }


def pytest_unconfigure(config: pytest.Config) -> None:
    state: Dict[str, Any] = getattr(config, "_omnidash_v2_isolation", None) or {}
    if not state:
        return

    if "v2.backend.services.db" in sys.modules:
        db_mod = sys.modules["v2.backend.services.db"]
        if hasattr(db_mod, "db_checkpoint"):
            atexit.unregister(db_mod.db_checkpoint)

    for key, val in state.get("prior_env", {}).items():
        if val is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = val

    tmp_root = state.get("tmp_root")
    if tmp_root:
        shutil.rmtree(tmp_root, ignore_errors=True)


@pytest.fixture(scope="session", autouse=True)
def _isolate_v2_non_e2e_runtime(request: pytest.FixtureRequest):
    items = getattr(request.session, "items", [])
    if items and all(
        "v2/tests/e2e" in str(item.fspath).replace("\\", "/")
        for item in items
    ):
        yield
        return

    from v2.backend.core.config import settings
    from v2.backend.core.storage import vault_supervisor
    from v2.backend.services.db import db_checkpoint

    atexit.unregister(db_checkpoint)
    settings.clear_overrides()
    vault_supervisor.reset_paths()

    patched: List[Tuple[Any, str, Any]] = []

    def _stub(module: Any, attr: str, replacement: Any) -> None:
        if hasattr(module, attr):
            patched.append((module, attr, getattr(module, attr)))
            setattr(module, attr, replacement)

    def _noop(*args: Any, **kwargs: Any) -> None:
        return None

    def _noop_none(*args: Any, **kwargs: Any) -> None:
        return None

    import v2.backend.services.codeforces as cf_svc
    import v2.backend.services.contests as contests_svc
    import v2.backend.services.quote as quote_svc

    _stub(cf_svc, "fetch_cf_user_stats", _noop)
    _stub(cf_svc, "fetch_leetcode_stats", _noop)
    _stub(cf_svc, "fetch_github_stats", _noop)
    _stub(contests_svc, "refresh_contests", _noop)
    _stub(quote_svc, "fetch_online_quote", _noop_none)

    yield

    for mod, attr, orig in reversed(patched):
        setattr(mod, attr, orig)

    atexit.unregister(db_checkpoint)
