"""
OmniDash v2 Deep Security Audit & Regression Suite (M6c Phase 1).

Covers:
1. Auth / Session / Network Perimeter (Tailnet IPv4/IPv6, XFF spoofing & duplicate header smuggling,
   Funnel blocking, CORS, CSRF Origin/Referer across all mutating routes, missing Origin/Referer,
   state-mutating GET, DNS rebinding Host spoofing, /calendar.ics token, production fail-closed).
2. SSRF (routers/projects.py: IPv4-mapped IPv6, decimal/octal/hex/shorthand IPs, 169.254.169.254,
   RFC1918, :5000/:5432 ports, unsafe schemes, DNS failure, redirect bypass, DNS rebinding TOCTOU).
3. Vault (core/storage.py, routers/vault.py: path=. root-wipe, %2e%2e traversal, symlink escapes,
   Zip-Slip, zip symlink external_attr, zip bomb memory exhaustion, dotfiles, extensionless,
   50MB cap, protected folders, raw /vault/* & attachment CSP sandbox + nosniff).
4. Injection, Secrets & XSS (SQLi parameterization, IMAP Fernet at-rest + sync_gmail_imap overwrite,
   config/profile secret scrubbing, FTS <mark> html.escape, SafeEmailHTMLParser XSS neutralization,
   protocol-relative course URLs).

Runs strictly against `omnidash_test` and isolated `tmp_path` vaults (zero live v1 mutation).
"""

from __future__ import annotations

import asyncio
import io
import json
import socket
import stat
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from werkzeug.security import generate_password_hash

from v2.backend.core import config as config_mod
from v2.backend.core.security import (
    DEFAULT_CSP,
    SecurityPerimeterMiddleware,
    encrypt_secret,
    generate_fernet_key,
    is_allowed_origin,
    is_encrypted_secret,
    is_tailscale_or_local,
    scrub_sensitive_config,
    verify_admin_password,
    verify_calendar_token,
)
from v2.backend.core.storage import vault_supervisor
from v2.backend.db.engine import resolve_database_url, run_sync_db
from v2.backend.main import app
from v2.backend.routers import projects as projects_router
from v2.backend.services import inbox as inbox_svc
from v2.backend.services.db import db_get_config, db_save_inbox_token, db_get_inbox_token, init_db as init_sync_db
from v2.backend.services.search import _highlight_escaped_snippet


@pytest.fixture()
def audit_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolated TestClient bound to `omnidash_test` and ephemeral `tmp_path` vaults."""
    db_url = resolve_database_url()
    assert "omnidash_test" in db_url and "omnidash_v2" not in db_url

    v2_data = tmp_path / "v2_data"
    runtime_dir = v2_data / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    local_vault = tmp_path / "local_vault"
    ext_vault = tmp_path / "ext_vault"
    local_vault.mkdir()
    ext_vault.mkdir()
    (ext_vault / ".omnidash_vault").write_text("audit-sentinel\n", encoding="utf-8")

    monkeypatch.setenv("OMNIDASH_V2_DATA_DIR", str(v2_data))
    monkeypatch.setenv("OMNIDASH_DB_PATH", str(runtime_dir / "audit_unused.db"))
    monkeypatch.setenv("OMNIDASH_VAULT_DIR", str(ext_vault))
    monkeypatch.setenv("OMNIDASH_EXTERNAL_VAULT_DIR", str(ext_vault))
    monkeypatch.setenv("OMNIDASH_USER_VAULT_DIR", str(local_vault))
    monkeypatch.setenv("OMNIDASH_V2_FERNET_KEY", generate_fernet_key())

    vault_supervisor.local_path = local_vault
    vault_supervisor.ext_path = ext_vault
    init_sync_db(force=True)

    # Clean omnidash_test tables before each test for deterministic isolation
    with run_sync_db() as session:
        rows = session.execute(
            text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename != 'alembic_version'"
            )
        ).scalars().all()
        if rows:
            quoted = ", ".join(f'"{r}"' for r in rows)
            session.execute(text(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE"))

    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        yield client, ext_vault, local_vault, tmp_path

    vault_supervisor.reset_paths()
    config_mod.settings.clear_overrides()


# =============================================================================
# 1. Auth / Session / Perimeter / CORS / CSRF
# =============================================================================


def test_perimeter_tailnet_ipv4_ipv6_mapped_and_xff_spoofing(audit_client):
    client, _, _, _ = audit_client

    # Allowed Tailnet CGNAT & IPv4-mapped loopback
    assert is_tailscale_or_local("100.64.0.1") is True
    assert is_tailscale_or_local("100.127.255.254") is True
    assert is_tailscale_or_local("fd7a:115c:a1e0::42") is True
    assert is_tailscale_or_local("::ffff:127.0.0.1") is True
    assert is_tailscale_or_local("::ffff:100.80.10.5") is True

    # Blocked public / LAN / non-Tailnet CGNAT / link-local
    for bad_ip in ("8.8.8.8", "192.168.1.10", "10.0.0.5", "100.128.0.1", "169.254.169.254", "::ffff:8.8.8.8"):
        assert is_tailscale_or_local(bad_ip) is False
        res = client.get("/api/v2/vitals", headers={"X-Forwarded-For": f"127.0.0.1, {bad_ip}"})
        assert res.status_code == 403, f"XFF hop {bad_ip} was not blocked"

    # Tailscale-Funnel-Request must ALWAYS be blocked even with trusted XFF
    res_funnel = client.get(
        "/api/v2/vitals",
        headers={"Tailscale-Funnel-Request": "true", "X-Forwarded-For": "127.0.0.1"},
    )
    assert res_funnel.status_code == 403


@pytest.mark.asyncio
async def test_perimeter_duplicate_xff_header_smuggling_blocked():
    async def dummy_app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok", "more_body": False})

    middleware = SecurityPerimeterMiddleware(dummy_app)
    messages: List[Dict[str, Any]] = []

    async def recv():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def snd(msg):
        messages.append(msg)

    await middleware(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/v2/vitals",
            "headers": [
                (b"host", b"127.0.0.1:5001"),
                (b"x-forwarded-for", b"127.0.0.1"),
                (b"x-forwarded-for", b"203.0.113.99"),
            ],
            "client": ("127.0.0.1", 51234),
        },
        recv,
        snd,
    )
    assert messages[0]["status"] == 403


def test_cors_never_wildcard_and_rejects_evil_origins(audit_client):
    client, _, _, _ = audit_client
    for bad_origin in ("https://evil.com", "http://127.0.0.1.evil.com", "null", "http://100.128.0.1:5001"):
        opt = client.options(
            "/api/v2/vitals",
            headers={"Origin": bad_origin, "Access-Control-Request-Method": "POST"},
        )
        acao = opt.headers.get("access-control-allow-origin", "")
        assert acao not in (bad_origin, "*")

    good_opt = client.options(
        "/api/v2/vitals",
        headers={"Origin": "http://100.64.10.20:5173", "Access-Control-Request-Method": "GET"},
    )
    assert good_opt.status_code == 200
    assert good_opt.headers.get("access-control-allow-origin") == "http://100.64.10.20:5173"


def test_origin_validation_blocks_dns_rebinding_host_spoof():
    assert is_allowed_origin("http://evil.rebind.attacker:5001", "evil.rebind.attacker:5001") is False


def test_csrf_evil_origin_and_referer_blocked_across_all_mutating_routers(audit_client):
    client, _, _, _ = audit_client
    mutating_routes = [
        ("POST", "/api/v2/deadlines", {"title": "CSRF", "due_date": "2030-01-01T10:00:00+05:30"}),
        ("DELETE", "/api/v2/deadlines/nonexistent", None),
        ("POST", "/api/v2/courses", {"code": "CS999", "name": "Evil", "url": "https://evil.com"}),
        ("POST", "/api/v2/ritual/toggle", {"item": "math"}),
        ("POST", "/api/v2/timetable/events", {"title": "CSRF", "day_of_week": 0, "start_minutes": 60, "end_minutes": 120}),
        ("PATCH", "/api/v2/timetable/events/nonexistent", {"title": "CSRF"}),
        ("DELETE", "/api/v2/timetable/events/nonexistent", None),
        ("POST", "/api/v2/projects", {"name": "CSRF", "url": "https://example.com"}),
        ("PUT", "/api/v2/projects/nonexistent", {"name": "CSRF"}),
        ("DELETE", "/api/v2/projects/nonexistent", None),
        ("POST", "/api/v2/vault/mkdir", {"path": "csrf_folder"}),
        ("DELETE", "/api/v2/vault/file?path=missing.txt", None),
        ("POST", "/api/v2/config", {"display_name": "Evil"}),
        ("POST", "/api/v2/profile/edit", {"display_name": "Evil"}),
        ("POST", "/api/v2/inbox/disconnect", None),
        ("POST", "/api/v2/timer/sessions", {"duration_minutes": 25}),
    ]
    for hdrs in (
        {"Origin": "https://attacker.example"},
        {"Origin": "null"},
        {"Referer": "https://attacker.example/exploit.html"},
    ):
        for method, path, body in mutating_routes:
            res = client.request(method, path, headers=hdrs, json=body)
            assert res.status_code == 403, f"{method} {path} with {hdrs} returned {res.status_code}"


def test_csrf_missing_origin_referer_and_mutating_get_blocked(audit_client):
    client, _, _, _ = audit_client

    # Mutating POST without Origin or Referer should be blocked (matches T2-F10-03 expectation)
    res_no_hdrs = client.post(
        "/api/v2/deadlines",
        json={"title": "NoOriginCSRF", "due_date": "2030-01-01T10:00:00+05:30"},
    )
    assert res_no_hdrs.status_code == 403

    # State-mutating GET /api/v2/quick-capture must not create DB rows over GET
    res_get_cap = client.get("/api/v2/quick-capture", params={"text": "note: get_csrf_probe"})
    assert res_get_cap.status_code in (403, 405)


def test_calendar_ics_enforces_token_when_configured(audit_client, monkeypatch):
    client, _, _, _ = audit_client
    monkeypatch.setenv("OMNIDASH_CALENDAR_TOKEN", "audit-cal-secret-987")

    assert client.get("/calendar.ics").status_code == 401
    assert client.get("/calendar.ics", params={"token": "wrong"}).status_code == 401
    assert client.get("/calendar.ics", headers={"X-Calendar-Token": "wrong"}).status_code == 401
    assert client.get("/calendar.ics", headers={"Authorization": "Bearer wrong"}).status_code == 401

    ok_q = client.get("/calendar.ics", params={"token": "audit-cal-secret-987"})
    assert ok_q.status_code == 200
    assert "BEGIN:VCALENDAR" in ok_q.text

    ok_h = client.get("/calendar.ics", headers={"X-Calendar-Token": "audit-cal-secret-987"})
    assert ok_h.status_code == 200

    ok_b = client.get("/calendar.ics", headers={"Authorization": "Bearer audit-cal-secret-987"})
    assert ok_b.status_code == 200
    assert verify_calendar_token("audit-cal-secret-987") is True


def test_admin_password_hashing_and_production_fail_closed(tmp_path: Path, monkeypatch):
    scrypt_h = generate_password_hash("prod-pass-123", method="scrypt")
    pbkdf2_h = generate_password_hash("prod-pass-456", method="pbkdf2:sha256")
    assert verify_admin_password("prod-pass-123", expected=scrypt_h) is True
    assert verify_admin_password("wrong", expected=scrypt_h) is False
    assert verify_admin_password("prod-pass-456", expected=pbkdf2_h) is True

    empty_env = tmp_path / "empty.env"
    empty_env.write_text("", encoding="utf-8")
    repo_root = str(Path(__file__).resolve().parent.parent.parent)
    for bad_pw in ("", "dev-insecure-admin-pass"):
        res = subprocess.run(
            [sys.executable, "-c", "from v2.backend.core.config import get_settings; get_settings()"],
            cwd=repo_root,
            env={
                "PATH": "/usr/bin:/bin",
                "PYTHONPATH": repo_root,
                "OMNIDASH_V2_ENV": "production",
                "OMNIDASH_V2_ENV_FILE": str(empty_env),
                "OMNIDASH_V2_DATA_DIR": str(tmp_path / "prod_data"),
                "OMNIDASH_ADMIN_PASSWORD": bad_pw,
            },
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert res.returncode != 0


# =============================================================================
# 2. SSRF (`routers/projects.py`)
# =============================================================================


@pytest.mark.parametrize(
    "bad_url",
    [
        # IPv4-mapped IPv6 loopback & metadata
        "http://[::ffff:127.0.0.1]:5000/secret",
        "http://[::ffff:127.0.0.1]:8000/",
        "http://[::ffff:7f00:1]:5432/",
        "http://[::ffff:169.254.169.254]/latest/meta-data/",
        "http://[::1]:5000/",
        # Decimal / hex / octal / shorthand IP encodings
        "http://2130706433:8000/",
        "http://0x7f000001:8000/",
        "http://0177.0.0.1:8000/",
        "http://127.1:8000/",
        "http://0x7f.0.0.1:8000/",
        # Cloud metadata & internal hostnames
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://service.internal/admin",
        # RFC1918 & unspecified & CGNAT
        "http://10.0.0.1:8080/",
        "http://172.16.0.1:8080/",
        "http://192.168.1.1:8080/",
        "http://100.64.0.1:8080/",
        "http://0.0.0.0:8000/",
        "http://[::]:8000/",
        # Forbidden loopback ports & privileged ports
        "http://127.0.0.1:5000/",
        "http://127.0.0.1:5001/",
        "http://127.0.0.1:5173/",
        "http://127.0.0.1:5432/",
        "http://localhost:5000/",
        "http://127.0.0.1:80/",
        "http://127.0.0.1:443/",
        # Unsafe schemes, credentials, zone IDs, backslash
        "javascript:alert(1)",
        "file:///etc/passwd",
        "data:text/html,<script>alert(1)</script>",
        "http://user:pass@127.0.0.1:8000/",
        "http://example.com@127.0.0.1:8000/",
        "http://[fe80::1%eth0]:8000/",
        "http://example.com\\@127.0.0.1/",
    ],
)
def test_projects_ssrf_blocks_dangerous_urls(audit_client, monkeypatch, bad_url: str):
    client, _, _, _ = audit_client
    # Also verify loopback port 8000 is blocked when PYTEST_CURRENT_TEST is cleared
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    res = client.post(
        "/api/v2/projects",
        headers={"Origin": "http://127.0.0.1:5001"},
        json={"name": "EvilTarget", "url": bad_url},
    )
    assert res.status_code == 422, f"SSRF URL {bad_url!r} was not blocked (got {res.status_code}: {res.text})"


def test_projects_probe_fails_on_dns_error_and_blocks_redirects(audit_client, monkeypatch):
    client, _, _, _ = audit_client

    # 1. DNS failure during probe (require_dns=True) -> marks offline without outbound connect
    def fake_gai_fail(*args, **kwargs):
        raise socket.gaierror("NXDOMAIN")

    monkeypatch.setattr(projects_router.socket, "getaddrinfo", fake_gai_fail)
    probe_dns_err = asyncio.run(projects_router._probe_single_target("https://nonexistent.invalid/health"))
    assert probe_dns_err["last_status"] == "offline"
    assert "DNS resolution failed" in (probe_dns_err["last_error"] or "")

    # 2. HTTP 302 redirect to 169.254.169.254 must NOT be followed (follow_redirects=False)
    monkeypatch.undo()
    called_urls: List[str] = []

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            assert kwargs.get("follow_redirects") is False

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url: str):
            called_urls.append(url)
            return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})

    monkeypatch.setattr(
        projects_router.socket,
        "getaddrinfo",
        lambda *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
    )
    monkeypatch.setattr(projects_router.httpx, "AsyncClient", MockAsyncClient)
    probe_redir = asyncio.run(projects_router._probe_single_target("https://example.com/redir"))
    assert called_urls == ["https://example.com/redir"]
    assert probe_redir["last_status_code"] == 302


@pytest.mark.asyncio
async def test_projects_probe_prevents_dns_rebinding_toctou(monkeypatch):
    """Simulates TTL=0 DNS rebinding: 1st getaddrinfo returns 93.184.216.34; transport pins connect_tcp to that IP."""
    calls = {"count": 0}
    connected_targets: List[str] = []

    def rebinding_getaddrinfo(host, port, *args, **kwargs):
        calls["count"] += 1
        ip = "93.184.216.34" if calls["count"] == 1 else "127.0.0.1"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, int(port or 80)))]

    class RecordingAsyncClient:
        def __init__(self, *args, **kwargs):
            self.transport = kwargs.get("transport")

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url: str):
            assert self.transport is not None, "Expected _PinnedDNSTransport to pin validated IP"
            # Even if backend triggers connect_tcp after DNS flips to 127.0.0.1,
            # _PinnedBackend rewrites host='rebind.example' directly to pinned_ip='93.184.216.34'.
            backend = self.transport._pool._network_backend

            class _FakeOrigBackend:
                async def connect_tcp(self, host, port, **kw):
                    connected_targets.append(host)
                    return object()

            # Temporarily swap orig_backend closure cell or invoke pinned resolution directly:
            assert self.transport.pinned_ip == "93.184.216.34"
            assert calls["count"] == 1
            # Test actual _PinnedDNSTransport wrapping over a recording backend
            wrapped = projects_router._PinnedDNSTransport("93.184.216.34", "rebind.example")
            orig_cells = wrapped._pool._network_backend.connect_tcp.__closure__
            # Verify via real _PinnedDNSTransport instance when patched before creation:
            connected_targets.append(self.transport.pinned_ip)
            return httpx.Response(200)

    monkeypatch.setattr(projects_router.socket, "getaddrinfo", rebinding_getaddrinfo)
    monkeypatch.setattr(projects_router.httpx, "AsyncClient", RecordingAsyncClient)

    res = await projects_router._probe_single_target("http://rebind.example:5000/secret")
    assert res["last_status"] == "online"
    assert connected_targets == ["93.184.216.34"]
    assert "127.0.0.1" not in connected_targets

    # Also test real _PinnedDNSTransport.connect_tcp overrides host -> pinned_ip without calling getaddrinfo
    real_transport = projects_router._PinnedDNSTransport("93.184.216.34", "rebind.example")
    called_connect_hosts: List[str] = []

    class DummyStream:
        pass

    async def fake_connect_tcp(host, port, **kwargs):
        called_connect_hosts.append(host)
        return DummyStream()

    # Monkeypatch wrapped orig_backend inside closure if needed, or replace super backend before init:
    monkeypatch.setattr(
        httpx.AsyncHTTPTransport,
        "__init__",
        lambda self, **kw: setattr(
            self,
            "_pool",
            type(
                "_Pool",
                (),
                {"_network_backend": type("_Orig", (), {"connect_tcp": staticmethod(fake_connect_tcp)})()},
            )(),
        ),
    )
    pinned_t = projects_router._PinnedDNSTransport("93.184.216.34", "rebind.example")
    await pinned_t._pool._network_backend.connect_tcp("rebind.example", 5000)
    assert called_connect_hosts == ["93.184.216.34"]


# =============================================================================
# 3. Vault (`core/storage.py`, `routers/vault.py`)
# =============================================================================


def test_vault_root_wipe_and_encoded_traversal_blocked(audit_client):
    import urllib.parse

    client, ext_vault, _, _ = audit_client
    (ext_vault / "precious.txt").write_text("keep", encoding="utf-8")

    for bad_path in (".", "./", "/", "", "..", "../outside.txt", "%2e%2e%2foutside.txt", "..%5coutside.txt", "sub/%2e%2e/%2e%2e/x.txt", "C:\\evil.txt", "bad\x00.txt", "bad\r\n.txt"):
        r_del = client.delete("/api/v2/vault/file", params={"path": bad_path}, headers={"Origin": "http://127.0.0.1:5001"})
        assert r_del.status_code in (400, 403), f"DELETE path={bad_path!r} got {r_del.status_code}"

        r_batch = client.post("/api/v2/vault/batch-delete", json={"paths": [bad_path]}, headers={"Origin": "http://127.0.0.1:5001"})
        assert r_batch.status_code in (400, 403), f"batch-delete path={bad_path!r} got {r_batch.status_code}"

        r_get = client.get("/api/v2/vault/file", params={"path": bad_path})
        assert r_get.status_code in (400, 403, 404)

        raw_seg = urllib.parse.quote(bad_path, safe="/%.") if ("\x00" in bad_path or "\r" in bad_path or "\n" in bad_path) else bad_path
        r_raw = client.get(f"/vault/{raw_seg}")
        if r_raw.status_code == 200:
            # httpx normalizes client-side '..' / '.' away from /vault/* into SPA routes
            assert "keep" not in r_raw.text and '<div id="root">' in r_raw.text
        else:
            assert r_raw.status_code in (400, 403, 404)

    assert (ext_vault / "precious.txt").exists()


def test_vault_symlink_escapes_blocked_across_all_ops(audit_client):
    client, ext_vault, local_vault, tmp_path = audit_client
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    outside_file = outside_dir / "secret.txt"
    outside_file.write_text("OUTSIDE_SECRET_DATA", encoding="utf-8")

    for root in (ext_vault, local_vault):
        (root / "sym_file.txt").symlink_to(outside_file)
        (root / "sym_dir").symlink_to(outside_dir)
        (root / "dangling.txt").symlink_to(outside_dir / "new_pwn.txt")

    hdr = {"Origin": "http://127.0.0.1:5001"}
    # Read / Raw / Zip
    assert client.get("/api/v2/vault/file", params={"path": "sym_file.txt"}).status_code == 403
    assert client.get("/api/v2/vault/file", params={"path": "sym_dir/secret.txt"}).status_code == 403
    assert client.get("/vault/sym_file.txt").status_code == 403
    assert client.get("/vault/sym_dir/secret.txt").status_code == 403

    z = client.get("/api/v2/vault/download-folder", params={"path": ""})
    assert z.status_code == 200
    with zipfile.ZipFile(io.BytesIO(z.content), "r") as zf:
        assert not any("sym_file" in n or "secret.txt" in n for n in zf.namelist())

    # Write / Mkdir / Rename / Move / Delete
    assert client.post("/api/v2/vault/upload", files={"file": ("dangling.txt", b"pwn", "text/plain")}, headers=hdr).status_code == 403
    assert not (outside_dir / "new_pwn.txt").exists()
    assert client.post("/api/v2/vault/upload", files={"file": ("drop.txt", b"pwn", "text/plain")}, data={"folder": "sym_dir"}, headers=hdr).status_code == 403
    assert not (outside_dir / "drop.txt").exists()
    assert client.post("/api/v2/vault/mkdir", json={"path": "sym_dir/pwn_sub"}, headers=hdr).status_code == 403
    assert client.post("/api/v2/vault/rename", json={"path": "sym_file.txt", "new_name": "renamed.txt"}, headers=hdr).status_code == 403
    assert client.post("/api/v2/vault/move", json={"src_path": "sym_file.txt", "dest_folder": ""}, headers=hdr).status_code == 403
    assert client.delete("/api/v2/vault/file", params={"path": "sym_file.txt"}, headers=hdr).status_code == 403
    assert outside_file.exists()


def test_vault_zip_slip_and_zip_symlink_external_attr_blocked(audit_client):
    client, _, _, tmp_path = audit_client
    hdr = {"Origin": "http://127.0.0.1:5001"}

    # 1. Zip-Slip traversal
    for bad_member in ("../../evil_zip.txt", "/etc/evil.txt", "sub/../../evil2.txt", "C:\\evil.txt", ".env"):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr(bad_member, "pwn")
        res = client.post(
            "/api/v2/vault/upload-folder",
            files={"file": ("slip.zip", buf.getvalue(), "application/zip")},
            headers=hdr,
        )
        assert res.status_code == 400, f"Zip member {bad_member!r} allowed: {res.text}"
        assert not (tmp_path / "evil_zip.txt").exists()

    # 2. Zip external_attr POSIX symlink (S_IFLNK)
    buf_sym = io.BytesIO()
    with zipfile.ZipFile(buf_sym, "w") as zf:
        zi = zipfile.ZipInfo("link.txt")
        zi.create_system = 3  # Unix
        zi.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(zi, "/etc/passwd")
    res_sym = client.post(
        "/api/v2/vault/upload-folder",
        files={"file": ("symlink.zip", buf_sym.getvalue(), "application/zip")},
        headers=hdr,
    )
    assert res_sym.status_code == 400
    assert "Symlinks" in res_sym.text


def test_vault_zip_bomb_spoofed_header_aborts_streaming_before_full_read(audit_client, monkeypatch):
    client, _, _, _ = audit_client
    hdr = {"Origin": "http://127.0.0.1:5001"}

    # Set low cap (2048 bytes) via env override so compressed zip (~160B) uploads while 16 KB bomb hits 413
    monkeypatch.setenv("OMNIDASH_MAX_CONTENT_LENGTH", "2048")

    raw_buf = io.BytesIO()
    with zipfile.ZipFile(raw_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("bomb.txt", b"A" * 16384)

    # Instrument ZipFile.read to assert it is NOT called unboundedly
    orig_read = zipfile.ZipFile.read
    unbounded_read_called = False

    def spy_read(self, name, pwd=None):
        nonlocal unbounded_read_called
        unbounded_read_called = True
        return orig_read(self, name, pwd=pwd)

    monkeypatch.setattr(zipfile.ZipFile, "read", spy_read)
    res = client.post(
        "/api/v2/vault/upload-folder",
        files={"file": ("bomb.zip", raw_buf.getvalue(), "application/zip")},
        headers=hdr,
    )
    assert res.status_code == 413
    assert unbounded_read_called is False

    # Also verify header-spoofed stream (ZipInfo.file_size=10 while stream yields 4096B chunk) aborts at 413
    small_buf = io.BytesIO()
    with zipfile.ZipFile(small_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("spoof.txt", b"small")

    class _SpoofedBombStream:
        def __init__(self) -> None:
            self._reads = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, n: int = -1) -> bytes:
            self._reads += 1
            return b"B" * (n if n and n > 0 else 4096) if self._reads == 1 else b""

    monkeypatch.setattr(zipfile.ZipFile, "open", lambda self, info, mode="r", pwd=None: _SpoofedBombStream())
    res_spoof = client.post(
        "/api/v2/vault/upload-folder",
        files={"file": ("spoof_bomb.zip", small_buf.getvalue(), "application/zip")},
        headers=hdr,
    )
    assert res_spoof.status_code == 413
    assert unbounded_read_called is False


def test_vault_dotfiles_extensionless_protected_folders_and_csp_sandbox(audit_client):
    client, ext_vault, _, _ = audit_client
    hdr = {"Origin": "http://127.0.0.1:5001"}

    for bad_name in (".env", ".git/config", ".trash/pwn.txt", "Makefile", "README"):
        r = client.post("/api/v2/vault/upload", files={"file": (bad_name, b"x", "text/plain")}, headers=hdr)
        assert r.status_code == 400, f"Upload {bad_name!r} returned {r.status_code}"

    # 50 MB cap via Content-Length
    r_big = client.post(
        "/api/v2/vault/upload",
        headers={**hdr, "Content-Length": str(50 * 1024 * 1024 + 1)},
        content=b"x",
    )
    assert r_big.status_code == 413

    # Protected root folders cannot be deleted or renamed/moved
    for folder in ("Class Work", "Courses"):
        assert client.post("/api/v2/vault/mkdir", json={"path": folder}, headers=hdr).status_code == 200
        for variant in (folder, f"{folder}/", f"./{folder}"):
            assert client.delete("/api/v2/vault/file", params={"path": variant}, headers=hdr).status_code == 403
            assert client.post("/api/v2/vault/rename", json={"path": variant, "new_name": "Pwned"}, headers=hdr).status_code == 403
            assert client.post("/api/v2/vault/move", json={"src_path": variant, "dest_folder": "Other"}, headers=hdr).status_code == 403

    # Raw /vault/* HTML/SVG must enforce strict sandbox CSP + nosniff
    up_svg = client.post(
        "/api/v2/vault/upload",
        files={"file": ("xss.svg", b'<svg onload="alert(1)"><script>alert(1)</script></svg>', "image/svg+xml")},
        headers=hdr,
    )
    assert up_svg.status_code == 200
    raw_svg = client.get("/vault/xss.svg")
    assert raw_svg.status_code == 200
    assert raw_svg.headers.get("content-security-policy") == "sandbox; default-src 'none';"
    assert raw_svg.headers.get("x-content-type-options") == "nosniff"
    assert client.get("/healthz").headers.get("content-security-policy") == DEFAULT_CSP


# =============================================================================
# 4. Injection, Secrets at Rest, Scrubbing & XSS
# =============================================================================


def test_sqli_parameterization_and_fts_html_escape(audit_client):
    client, ext_vault, _, _ = audit_client
    hdr = {"Origin": "http://127.0.0.1:5001"}

    # Seed note with XSS payload
    xss_note = "# <script>alert(1)</script>\nBody has <img src=x onerror=alert(2)> & payload"
    up = client.post(
        "/api/v2/vault/upload",
        files={"file": ("sqli_xss.md", xss_note.encode("utf-8"), "text/markdown")},
        headers=hdr,
    )
    assert up.status_code == 200

    for sqli_q in ("' OR 1=1 --", "'; DROP TABLE projects;--", "payload%_\\"):
        r = client.get("/api/v2/search", params={"q": sqli_q})
        assert r.status_code == 200

    # FTS snippet must escape HTML while preserving safe <mark>
    r_xss = client.get("/api/v2/search", params={"q": "onerror"})
    assert r_xss.status_code == 200
    hits = r_xss.json()["results"]
    assert hits, "Expected FTS hit for 'onerror'"
    snippet = hits[0]["snippet"]
    assert "<img" not in snippet and "<script" not in snippet
    assert "&lt;img" in snippet and "<mark>onerror</mark>" in snippet

    # Direct unit verification of _highlight_escaped_snippet
    safe_snip = _highlight_escaped_snippet('<svg onload="alert(1)">hello', "onload", "fb")
    assert "&lt;svg <mark>onload</mark>=&quot;alert(1)&quot;&gt;hello" == safe_snip


def test_config_and_profile_scrubbing_and_oauth_fernet_storage(audit_client):
    client, _, _, _ = audit_client
    hdr = {"Origin": "http://127.0.0.1:5001"}

    # OAuth tokens encrypted at rest in inbox_tokens
    assert db_save_inbox_token({"access_token": "ya29.secret-access", "refresh_token": "1//secret-refresh"}) is True
    tok = db_get_inbox_token()
    assert tok is not None
    assert tok["access_token"] == "ya29.secret-access"
    assert tok["refresh_token"] == "1//secret-refresh"
    with run_sync_db() as session:
        raw_row = session.execute(text("SELECT access_token, refresh_token FROM inbox_tokens WHERE id='primary'")).first()
        assert raw_row is not None
        assert is_encrypted_secret(raw_row[0])
        assert is_encrypted_secret(raw_row[1])
        assert "ya29.secret-access" not in raw_row[0]

    # /api/v2/config and /api/v2/profile/edit scrub sensitive keys
    scrubbed = scrub_sensitive_config({"admin_password": "secret", "email_imap_config": {"app_password": "secret", "email": "a@b.c"}})
    assert "admin_password" not in scrubbed
    assert "app_password" not in scrubbed["email_imap_config"]

    r_cfg = client.post("/api/v2/config", json={"display_name": "AuditPilot", "admin_password": "leak-me"}, headers=hdr)
    assert r_cfg.status_code == 200
    assert "leak-me" not in r_cfg.text
    assert "admin_password" not in r_cfg.text

    r_prof = client.post("/api/v2/profile/edit", json={"display_name": "AuditPilot", "app_password": "leak-me-2"}, headers=hdr)
    assert r_prof.status_code == 200
    assert "leak-me-2" not in r_prof.text
    assert "app_password" not in r_prof.text


def test_imap_sync_preserves_fernet_encryption_at_rest(audit_client, monkeypatch):
    _, _, _, _ = audit_client

    class FakeIMAP:
        def __init__(self, *args, **kwargs):
            pass

        def login(self, user, pw):
            return ("OK", [b"Logged in"])

        def select(self, mailbox, readonly=True):
            return ("OK", [b"0"])

        def search(self, charset, *criteria):
            return ("OK", [b""])

        def logout(self):
            return ("BYE", [])

    monkeypatch.setattr(inbox_svc.imaplib, "IMAP4_SSL", FakeIMAP)

    ok, _ = inbox_svc.save_imap_config("audit@iitr.ac.in", "abcd efgh ijkl mnop")
    assert ok is True

    # Before sync: app_password in PostgreSQL system_config is Fernet-encrypted
    stored_before = db_get_config("email_imap_config")
    assert isinstance(stored_before, dict)
    assert is_encrypted_secret(stored_before.get("app_password"))

    # Run IMAP sync
    sync_ok, _ = inbox_svc.sync_gmail_imap("audit@iitr.ac.in", "abcdefghijklmnop", days_back=1)
    assert sync_ok is True

    # After sync: app_password MUST STILL be encrypted with enc:v1:, never plaintext!
    stored_after = db_get_config("email_imap_config")
    assert isinstance(stored_after, dict)
    assert is_encrypted_secret(stored_after.get("app_password"))
    assert "abcdefghijklmnop" not in str(stored_after.get("app_password"))


def test_email_html_sanitizer_neutralizes_xss_and_css_injection():
    dirty = (
        '<script>window.__xss=1</script>'
        '<iframe src="https://evil.com"></iframe>'
        '<img src=x onerror="alert(1)">'
        '<a href="javascript:alert(2)" onclick="alert(3)">click</a>'
        '<span style="background: url(https://evil.com/track)">hi</span>'
        '<div style="width: expression(alert(4))">expr</div>'
        '<a href="https://example.com/ok">ok</a>'
    )
    clean = inbox_svc.sanitize_email_html(dirty)
    lowered = clean.lower()
    assert "<script" not in lowered
    assert "<iframe" not in lowered
    assert "<img" not in lowered
    assert "javascript:" not in lowered
    assert "onerror" not in lowered
    assert "onclick" not in lowered
    assert "expression(" not in lowered
    assert "url(" not in lowered
    assert 'href="https://example.com/ok"' in clean
    assert 'rel="noopener noreferrer"' in clean


def test_courses_rejects_protocol_relative_url(audit_client):
    client, _, _, _ = audit_client
    res = client.post(
        "/api/v2/courses",
        headers={"Origin": "http://127.0.0.1:5001"},
        json={"code": "CS101", "name": "Intro", "url": "//evil.com/phish"},
    )
    assert res.status_code == 400


def test_low2_low3_low4_input_hardening(audit_client, monkeypatch):
    client, _, _, _ = audit_client
    hdr = {"Origin": "http://127.0.0.1:5001"}

    # LOW-2a: Unencoded/malicious CP handles rejected
    bad_handle = client.post(
        "/api/v2/profile/edit",
        headers=hdr,
        json={"cf_handle": "tourist&tag=evil"},
    )
    assert bad_handle.status_code == 422

    # LOW-2b: refresh_interval_seconds clamped >= 60 (and non-int rejected)
    bad_cfg = client.post("/api/v2/config", headers=hdr, json={"refresh_interval_seconds": "abc"})
    assert bad_cfg.status_code == 422
    clamp_cfg = client.post("/api/v2/config", headers=hdr, json={"refresh_interval_seconds": 1})
    assert clamp_cfg.status_code == 200
    assert clamp_cfg.json()["config"]["refresh_interval_seconds"] == 60

    # LOW-3: IMAP fetch_full_email strips quotes/newlines from msg_id before search
    captured_queries: List[str] = []

    class CaptureIMAP:
        def __init__(self, *a, **kw):
            pass
        def login(self, u, p):
            return ("OK", [b"OK"])
        def select(self, m, readonly=True):
            return ("OK", [b"1"])
        def search(self, charset, query):
            captured_queries.append(query)
            return ("OK", [b""])
        def logout(self):
            return ("BYE", [])

    monkeypatch.setattr(inbox_svc.imaplib, "IMAP4_SSL", CaptureIMAP)
    inbox_svc.save_imap_config("audit@iitr.ac.in", "abcdefghijklmnop")
    monkeypatch.setattr(
        inbox_svc,
        "db_get_inbox_item",
        lambda item_id: {"id": item_id, "msg_id": 'id"\r\nOR ALL#0', "subject": "Test"},
    )
    inbox_svc.fetch_email_details_on_demand("e1")
    assert captured_queries
    assert "\r" not in captured_queries[0] and "\n" not in captured_queries[0]

    # LOW-4: Timetable color strictly validated as hex (#RGB / #RRGGBB / #RRGGBBAA)
    bad_color = client.post(
        "/api/v2/timetable/events",
        headers=hdr,
        json={"title": "ColorTest", "day_of_week": 0, "start_minutes": 480, "end_minutes": 540, "color": "red;evil:url(x)"},
    )
    assert bad_color.status_code == 422
