"""Isolated E2E test harness and session/function fixtures for OmniDash v2.

Strictly avoids top-level imports of Playwright, asyncpg, SQLAlchemy, or Alembic
so ``pytest --collect-only v2/tests/e2e`` and non-DB sanity tests run cleanly
even before PostgreSQL is started.
"""

from __future__ import annotations

import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.server
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import threading
import time
import urllib.parse
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import httpx
import pytest

REPO_ROOT = Path("/home/insan/omnidash")
V1_RUNTIME_DIR = REPO_ROOT / "data" / "runtime"
V1_USER_VAULT_DIR = REPO_ROOT / "user_vault"
V2_ENV_FILE = REPO_ROOT / "v2" / ".env"
V2_FRONTEND_INDEX = REPO_ROOT / "v2" / "frontend" / "dist" / "index.html"

DEFAULT_E2E_DB_URL = (
    "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/omnidash_test"
)
FORBIDDEN_PORTS = frozenset({5000, 5001, 5173, 5432})
ALLOWED_DB_HOSTS = frozenset({"127.0.0.1", "localhost"})
ALLOWED_DB_SCHEMES = frozenset(
    {
        "postgresql",
        "postgresql+asyncpg",
        "postgresql+psycopg",
        "postgresql+psycopg2",
    }
)
FORBIDDEN_DB_QUERY_PARAMS = frozenset(
    {"host", "hostaddr", "dbname", "options", "service", "servicefile"}
)
CHROME_FALLBACK_PATH = "/usr/bin/google-chrome"


def _redact_db_url(url: str) -> str:
    """Return URL with password masked for safe error reporting."""
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return "<unparseable-url>"
    if parsed.password is None:
        return url
    user = parsed.username or ""
    host = parsed.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port = f":{parsed.port}" if parsed.port is not None else ""
    netloc = f"{user}:***@{host}{port}" if user else f"***@{host}{port}"
    return urllib.parse.urlunparse(parsed._replace(netloc=netloc))


def validate_e2e_db_url(url: str) -> str:
    """Validate that an E2E database URL targets local ``omnidash_test`` only.

    Rejects production DBs (``omnidash_v2``, ``postgres``), SQLite paths,
    ``data/runtime`` references, backslashes, non-allowlisted schemes,
    trailing slashes/extra path segments, dangerous query parameters,
    empty DB names, and non-local hosts.
    """
    if not isinstance(url, str) or not url.strip():
        raise RuntimeError("OMNIDASH_V2_DATABASE_URL must be a non-empty string.")

    cleaned = url.strip()
    safe_repr = _redact_db_url(cleaned)

    if "data/runtime" in cleaned.lower() or "\\" in cleaned:
        raise RuntimeError(
            f"Refusing E2E DB URL with unsafe runtime path or backslash: {safe_repr!r}"
        )

    parsed = urllib.parse.urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ALLOWED_DB_SCHEMES:
        raise RuntimeError(
            f"E2E DB URL scheme {scheme!r} is not in allowlist "
            f"{sorted(ALLOWED_DB_SCHEMES)} ({safe_repr!r})"
        )

    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_DB_HOSTS:
        raise RuntimeError(
            f"E2E DB URL host must be 127.0.0.1 or localhost, got {host!r} ({safe_repr!r})"
        )

    if parsed.path != "/omnidash_test":
        raise RuntimeError(
            f"E2E DB URL path must strictly be '/omnidash_test', got {parsed.path!r}"
        )

    qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    bad_params = sorted(k for k in qs if k.lower() in FORBIDDEN_DB_QUERY_PARAMS)
    if bad_params:
        raise RuntimeError(
            f"E2E DB URL contains forbidden query parameter(s): {bad_params}"
        )

    return cleaned


def to_asyncpg_dsn(url: str) -> str:
    """Validate and normalize a SQLAlchemy/PostgreSQL URL to a raw asyncpg DSN."""
    validated = validate_e2e_db_url(url)
    parsed = urllib.parse.urlparse(validated)
    return urllib.parse.urlunparse(parsed._replace(scheme="postgresql"))


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _compute_user_vault_manifest_sha256(vault_dir: Path) -> str:
    """Compute a deterministic metadata manifest SHA-256 without reading file payloads."""
    entries: list[str] = []
    if vault_dir.exists():
        for root, dirnames, filenames in os.walk(vault_dir, followlinks=False):
            dirnames.sort()
            filenames.sort()
            root_path = Path(root)
            for name in [*dirnames, *filenames]:
                full_path = root_path / name
                rel_path = full_path.relative_to(vault_dir).as_posix()
                st = os.lstat(full_path)
                if stat.S_ISLNK(st.st_mode):
                    kind = "symlink"
                elif stat.S_ISDIR(st.st_mode):
                    kind = "dir"
                else:
                    kind = "file"
                size = st.st_size if kind == "file" else 0
                entries.append(f"{rel_path}|{kind}|{size}|{st.st_mtime_ns}")

    entries.sort()
    payload = "\n".join(entries).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _compute_v1_baseline(
    runtime_dir: Path = V1_RUNTIME_DIR,
    user_vault_dir: Path = V1_USER_VAULT_DIR,
) -> dict[str, str]:
    """Capture SHA-256 digests of live v1 runtime DB/JSONs and user_vault manifest."""
    baseline: dict[str, str] = {}

    db_path = runtime_dir / "omnidash.db"
    if db_path.is_file():
        baseline["data/runtime/omnidash.db"] = _sha256_file(db_path)

    # Live v1 SQLite WAL reads transiently create and unlink a 0-byte -wal file;
    # only record non-empty WAL payloads so 0-byte vs absent WAL never flakes.
    wal_path = runtime_dir / "omnidash.db-wal"
    if wal_path.is_file() and wal_path.stat().st_size > 0:
        baseline["data/runtime/omnidash.db-wal"] = _sha256_file(wal_path)

    if runtime_dir.is_dir():
        # Exclude volatile API cache files that the live v1 service refreshes
        # autonomously — their hashes change regardless of test actions.
        _VOLATILE_CACHE_FILES = frozenset({
            "cf_cache.json", "github_cache.json", "leetcode_cache.json",
            "contests_cache.json",
        })
        json_files = sorted(
            p
            for p in runtime_dir.glob("*.json")
            if p.is_file() and not p.name.startswith(".")
            and p.name not in _VOLATILE_CACHE_FILES
        )
        for jf in json_files:
            baseline[f"data/runtime/{jf.name}"] = _sha256_file(jf)

        typing_stats = runtime_dir / "typing" / "stats.json"
        if typing_stats.is_file():
            baseline["data/runtime/typing/stats.json"] = _sha256_file(typing_stats)

    baseline["user_vault_manifest"] = _compute_user_vault_manifest_sha256(
        user_vault_dir
    )
    return baseline


@pytest.fixture(scope="session", autouse=True)
def v1_baseline_checksums() -> Iterator[dict[str, str]]:
    """Record live v1 baseline hashes before tests and assert zero changes after."""
    before = _compute_v1_baseline()
    yield before
    after = _compute_v1_baseline()

    diffs: list[str] = []
    all_keys = sorted(set(before.keys()) | set(after.keys()))
    for key in all_keys:
        b_val = before.get(key)
        a_val = after.get(key)
        if b_val != a_val:
            diffs.append(f"{key}: before={b_val!r} after={a_val!r}")

    assert not diffs, (
        "Live v1 state changed during E2E test session:\n  " + "\n  ".join(diffs)
    )


@pytest.fixture(scope="session")
def isolated_paths(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Provision completely isolated temporary data and vault directories."""
    root = tmp_path_factory.mktemp("omnidash_e2e")
    data_dir = root / "v2_data"
    local_vault = root / "local_vault"
    ext_vault = root / "ext_vault"
    backup_tmp = root / "backup_tmp"

    for path in (data_dir, local_vault, ext_vault, backup_tmp):
        path.mkdir(parents=True, exist_ok=True)

    (ext_vault / ".omnidash_vault").write_text("e2e-sentinel\n", encoding="utf-8")

    return {
        "root": root,
        "data_dir": data_dir,
        "local_vault": local_vault,
        "ext_vault": ext_vault,
        "backup_tmp": backup_tmp,
    }


def _parse_env_var_from_file(env_path: Path, key: str) -> str | None:
    """Safely parse a single key from a .env file using stdlib only."""
    if not env_path.is_file():
        return None
    for raw_line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() != key:
            continue
        val = v.strip()
        if val and val[0] in {'"', "'"}:
            quote = val[0]
            end_idx = val.find(quote, 1)
            val = val[1:end_idx] if end_idx != -1 else val[1:]
        else:
            val = re.split(r"\s+#", val, maxsplit=1)[0].strip()
        return val if val else None
    return None


def resolve_e2e_db_url(
    env: Mapping[str, str] | None = None,
    env_file: Path = V2_ENV_FILE,
) -> str:
    """Resolve and validate the E2E database URL in priority order.

    1. ``OMNIDASH_V2_DATABASE_URL`` from ``env`` / ``os.environ``
    2. ``OMNIDASH_TEST_DATABASE_URL`` from ``env`` / ``os.environ``
    3. ``OMNIDASH_TEST_DATABASE_URL`` from ``v2/.env``
    4. ``DEFAULT_E2E_DB_URL``
    """
    source_env = os.environ if env is None else env

    for var_name in ("OMNIDASH_V2_DATABASE_URL", "OMNIDASH_TEST_DATABASE_URL"):
        candidate = source_env.get(var_name, "").strip()
        if candidate:
            return validate_e2e_db_url(candidate)

    file_candidate = _parse_env_var_from_file(env_file, "OMNIDASH_TEST_DATABASE_URL")
    if file_candidate:
        return validate_e2e_db_url(file_candidate)

    return validate_e2e_db_url(DEFAULT_E2E_DB_URL)


@pytest.fixture(scope="session")
def e2e_db_url() -> str:
    """Return validated PostgreSQL test database URL targeting omnidash_test."""
    return resolve_e2e_db_url()


def _pick_free_port() -> int:
    for _ in range(25):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = int(sock.getsockname()[1])
        if port not in FORBIDDEN_PORTS:
            return port
    raise RuntimeError("Failed to allocate an ephemeral localhost port outside reserved set.")


def _find_alembic_ini() -> Path | None:
    for candidate in (
        REPO_ROOT / "v2" / "alembic.ini",
        REPO_ROOT / "v2" / "backend" / "alembic.ini",
    ):
        if candidate.is_file():
            return candidate
    return None


def _read_log_tail(log_path: Path, max_lines: int = 50) -> str:
    if not log_path.is_file():
        return ""
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[-max_lines:])


@pytest.fixture(scope="session")
def e2e_server(
    isolated_paths: dict[str, Path],
    e2e_db_url: str,
) -> Iterator[dict[str, Any]]:
    """Launch an isolated uvicorn v2.asgi:app subprocess on an ephemeral port."""
    if not V2_FRONTEND_INDEX.is_file():
        raise RuntimeError(
            f"Built frontend bundle missing at {V2_FRONTEND_INDEX}; run npm run build first."
        )

    port = _pick_free_port()
    base_url = f"http://127.0.0.1:{port}"
    cal_token = "e2e-test-cal-token"
    admin_password = "e2e-test-admin-password"
    fernet_key = base64.urlsafe_b64encode(
        hashlib.sha256(b"omnidash-e2e-test-fernet-key").digest()
    ).decode("ascii")

    e2e_env_file = isolated_paths["root"] / "e2e.env"
    e2e_env_file.write_text("", encoding="utf-8")
    log_path = isolated_paths["root"] / "e2e_server.log"

    env = os.environ.copy()
    env.update(
        {
            "PYTHONPATH": str(REPO_ROOT),
            "PYTEST_CURRENT_TEST": "e2e",
            "OMNIDASH_V2_ENV_FILE": str(e2e_env_file),
            "OMNIDASH_V2_FERNET_KEY": fernet_key,
            "OMNIDASH_V2_DATABASE_URL": e2e_db_url,
            "OMNIDASH_TEST_DATABASE_URL": e2e_db_url,
            "OMNIDASH_V2_DATA_DIR": str(isolated_paths["data_dir"]),
            "OMNIDASH_DB_PATH": str(isolated_paths["data_dir"] / "e2e_fallback.db"),
            "OMNIDASH_VAULT_DIR": str(isolated_paths["ext_vault"]),
            "OMNIDASH_EXTERNAL_VAULT_DIR": str(isolated_paths["ext_vault"]),
            "OMNIDASH_USER_VAULT_DIR": str(isolated_paths["local_vault"]),
            "OMNIDASH_ADMIN_PASSWORD": admin_password,
            "OMNIDASH_CALENDAR_TOKEN": cal_token,
            "CALENDAR_FEED_TOKEN": cal_token,
        }
    )

    alembic_ini = _find_alembic_ini()
    if alembic_ini is not None:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "alembic",
                "-c",
                str(alembic_ini),
                "upgrade",
                "head",
            ],
            cwd=str(REPO_ROOT),
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )

    with log_path.open("w", encoding="utf-8") as log_fh:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "v2.asgi:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            cwd=str(REPO_ROOT),
            env=env,
            stdout=log_fh,
            stderr=subprocess.STDOUT,
            text=True,
        )

    deadline = time.monotonic() + 20.0
    last_error = ""
    ready = False

    try:
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                output = _read_log_tail(log_path)
                raise RuntimeError(
                    f"e2e_server exited prematurely with code {proc.returncode}:\n{output}"
                )
            try:
                resp = httpx.get(f"{base_url}/healthz", timeout=1.0)
                if resp.status_code == 200:
                    ready = True
                    break
                last_error = f"HTTP {resp.status_code}: {resp.text}"
            except Exception as exc:  # noqa: BLE001
                last_error = repr(exc)
            time.sleep(0.15)

        if not ready:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
            output = _read_log_tail(log_path)
            raise RuntimeError(
                f"e2e_server failed /healthz within 20s ({last_error}):\n{output}"
            )

        yield {
            "base_url": base_url,
            "port": port,
            "data_dir": isolated_paths["data_dir"],
            "local_vault": isolated_paths["local_vault"],
            "ext_vault": isolated_paths["ext_vault"],
            "cal_token": cal_token,
            "admin_password": admin_password,
            "log_path": log_path,
        }
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)


def _reset_vault_dirs(local_vault: Path, ext_vault: Path) -> None:
    for vault_dir in (local_vault, ext_vault):
        if not vault_dir.exists():
            vault_dir.mkdir(parents=True, exist_ok=True)
            continue
        for child in list(vault_dir.iterdir()):
            if vault_dir == ext_vault and child.name == ".omnidash_vault":
                continue
            if child.is_symlink() or child.is_file():
                child.unlink()
            elif child.is_dir():
                shutil.rmtree(child)
    sentinel = ext_vault / ".omnidash_vault"
    if not sentinel.exists():
        sentinel.write_text("e2e-sentinel\n", encoding="utf-8")


async def _truncate_test_db_async(db_url: str) -> None:
    import asyncpg  # lazy import

    dsn = to_asyncpg_dsn(db_url)
    conn = await asyncpg.connect(dsn)
    try:
        rows = await conn.fetch(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public' AND tablename != 'alembic_version' "
            "ORDER BY tablename"
        )
        tables = [row["tablename"] for row in rows]
        if tables:
            quoted = ", ".join(f'"{name.replace(chr(34), chr(34) * 2)}"' for name in tables)
            await conn.execute(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE")
    finally:
        await conn.close()


def _truncate_test_db(db_url: str) -> None:
    validate_e2e_db_url(db_url)
    # Run asyncpg truncation in a worker thread so an active sync_playwright()
    # event loop on the main thread never collides with asyncio.run().
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(asyncio.run, _truncate_test_db_async(db_url))
        future.result()


@pytest.fixture(scope="function", autouse=True)
def clean_db_and_vault(
    request: pytest.FixtureRequest,
    isolated_paths: dict[str, Path],
    e2e_db_url: str,
) -> Iterator[None]:
    """Reset PostgreSQL tables and temp vaults before each server/browser/API test."""
    active = {"api_client", "raw_client", "page", "e2e_server"} & set(
        request.fixturenames
    )
    if active:
        _truncate_test_db(e2e_db_url)
        _reset_vault_dirs(isolated_paths["local_vault"], isolated_paths["ext_vault"])
    yield


@pytest.fixture(scope="function")
def api_client(e2e_server: dict[str, Any]) -> Iterator[httpx.Client]:
    """HTTP client pre-configured with trusted localhost Origin and Referer headers."""
    base_url = str(e2e_server["base_url"])
    with httpx.Client(
        base_url=base_url,
        headers={
            "Origin": base_url,
            "Referer": f"{base_url}/",
        },
        timeout=15.0,
    ) as client:
        yield client


@pytest.fixture(scope="function")
def raw_client(e2e_server: dict[str, Any]) -> Iterator[httpx.Client]:
    """HTTP client without Origin/Referer headers for CSRF/CORS perimeter tests."""
    with httpx.Client(
        base_url=str(e2e_server["base_url"]),
        timeout=15.0,
    ) as client:
        yield client


def _has_playwright_chromium_cache() -> bool:
    cache_dir = Path.home() / ".cache" / "ms-playwright"
    if not cache_dir.is_dir():
        return False
    return any(cache_dir.glob("chromium-*"))


@pytest.fixture(scope="package")
def browser() -> Iterator[Any]:
    """Launch headless Chromium scoped to the e2e package so Playwright shuts down cleanly."""
    from playwright.sync_api import sync_playwright  # lazy import

    with sync_playwright() as pw:
        browser_obj = None
        if _has_playwright_chromium_cache():
            try:
                browser_obj = pw.chromium.launch(headless=True)
            except Exception:  # noqa: BLE001
                browser_obj = pw.chromium.launch(
                    headless=True, executable_path=CHROME_FALLBACK_PATH
                )
        else:
            try:
                browser_obj = pw.chromium.launch(
                    headless=True, executable_path=CHROME_FALLBACK_PATH
                )
            except Exception:  # noqa: BLE001
                browser_obj = pw.chromium.launch(headless=True)

        try:
            yield browser_obj
        finally:
            if browser_obj is not None:
                browser_obj.close()


@pytest.fixture(scope="function")
def page(browser: Any, e2e_server: dict[str, Any]) -> Iterator[Any]:
    """Provide an isolated 1440x900 Playwright Page tracking errors and external CDN calls."""
    base_url = str(e2e_server["base_url"])
    context = browser.new_context(
        viewport={"width": 1440, "height": 900},
        base_url=base_url,
    )
    pg = context.new_page()

    pg.page_errors = []
    pg.console_errors = []
    pg.external_requests = []
    pg.dialogs = []

    pg.on("pageerror", lambda err: pg.page_errors.append(str(err)))
    pg.on(
        "console",
        lambda msg: (
            pg.console_errors.append(msg.text) if msg.type == "error" else None
        ),
    )

    def _on_request(req: Any) -> None:
        parsed = urllib.parse.urlparse(req.url)
        if parsed.scheme in {"http", "https"}:
            host = (parsed.hostname or "").lower()
            if host not in {"127.0.0.1", "localhost", "::1"}:
                pg.external_requests.append(req.url)

    def _on_dialog(dialog: Any) -> None:
        pg.dialogs.append(dialog.message)
        dialog.dismiss()

    pg.on("request", _on_request)
    pg.on("dialog", _on_dialog)

    try:
        yield pg
    finally:
        context.close()


class _ProbeHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _handle_request(self, send_body: bool) -> None:
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path

        if route == "/ok":
            status = 200
            body = json.dumps({"status": "ok"}).encode("utf-8")
        elif route == "/degraded":
            status = 503
            body = json.dumps({"status": "degraded"}).encode("utf-8")
        elif route == "/slow":
            qs = urllib.parse.parse_qs(parsed.query)
            try:
                delay = float(qs.get("delay", ["2.0"])[0])
            except (ValueError, IndexError):
                delay = 2.0
            delay = max(0.0, min(delay, 30.0))
            time.sleep(delay)
            status = 200
            body = json.dumps({"status": "ok", "delayed": delay}).encode("utf-8")
        else:
            status = 404
            body = json.dumps({"status": "not_found"}).encode("utf-8")

        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if send_body:
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            return

    def do_GET(self) -> None:
        self._handle_request(send_body=True)

    def do_HEAD(self) -> None:
        self._handle_request(send_body=False)


@pytest.fixture(scope="session")
def local_probe_server() -> Iterator[dict[str, str]]:
    """Run an ephemeral localhost HTTP server with /ok, /degraded, and /slow routes."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _ProbeHandler)
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    try:
        yield {
            "base_url": base_url,
            "ok_url": f"{base_url}/ok",
            "degraded_url": f"{base_url}/degraded",
            "slow_url": f"{base_url}/slow",
        }
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
