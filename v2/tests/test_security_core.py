"""
Comprehensive unit & ASGI integration tests for OmniDash v2 core security perimeter,
secret scrubbing, token/password verification, CORS, CSRF, IP allowlist, Funnel blocking,
body size caps, CSP headers, and SPA path traversal guards.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from werkzeug.security import generate_password_hash

from v2.backend.core import config as config_mod
from v2.backend.core.security import (
    DEFAULT_CSP,
    SecurityPerimeterMiddleware,
    build_cors_origin_regex,
    decrypt_secret,
    encrypt_secret,
    generate_fernet_key,
    is_allowed_origin,
    is_encrypted_secret,
    is_tailscale_or_local,
    scrub_sensitive_config,
    verify_admin_password,
    verify_calendar_token,
)
from v2.backend.main import app


@pytest.fixture()
def isolated_client(tmp_path, monkeypatch):
    v2_data = tmp_path / "v2_data"
    runtime_dir = v2_data / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    local_vault = tmp_path / "local_vault"
    ext_vault = tmp_path / "ext_vault"
    local_vault.mkdir()
    ext_vault.mkdir()
    (ext_vault / ".omnidash_vault").write_text("test-sentinel\n", encoding="utf-8")

    monkeypatch.setenv("OMNIDASH_V2_DATA_DIR", str(v2_data))
    monkeypatch.setenv("OMNIDASH_DB_PATH", str(runtime_dir / "sec_test.db"))
    monkeypatch.setenv("OMNIDASH_VAULT_DIR", str(ext_vault))
    monkeypatch.setenv("OMNIDASH_EXTERNAL_VAULT_DIR", str(ext_vault))
    monkeypatch.setenv("OMNIDASH_USER_VAULT_DIR", str(local_vault))

    from v2.backend.core.storage import vault_supervisor
    from v2.backend.services.db import init_db as init_v1_sync_db

    vault_supervisor.local_path = local_vault
    vault_supervisor.ext_path = ext_vault
    init_v1_sync_db(force=True)

    with TestClient(app) as client:
        yield client, ext_vault

    vault_supervisor.reset_paths()


def test_fernet_reexports_roundtrip(monkeypatch):
    key = generate_fernet_key()
    monkeypatch.setenv("OMNIDASH_V2_FERNET_KEY", key)
    token = encrypt_secret("imap-app-secret-123")
    assert is_encrypted_secret(token)
    assert encrypt_secret(token) == token
    assert decrypt_secret(token) == "imap-app-secret-123"


def test_scrub_sensitive_config_recursive_and_non_mutating():
    original = {
        "cf_handle": "tourist",
        "admin_password": "plain-password",
        "ADMIN_PASSWORD_HASH": "scrypt:abc",
        "calendar_feed_token": "cal-secret",
        "password_configured": True,
        "email_imap_config": {
            "email": "user@example.com",
            "app_password": "enc:v1:secret",
            "nested_list": [
                {"client_secret": "drop-me", "access_token": "drop-me-too", "host": "imap.gmail.com"},
                {"custom_api_key": "drop-api-key", "port": 993},
            ],
        },
    }
    snapshot = json.loads(json.dumps(original))
    scrubbed = scrub_sensitive_config(original)

    # Original must remain unmutated
    assert original == snapshot

    assert scrubbed["cf_handle"] == "tourist"
    assert scrubbed["password_configured"] is True
    assert "admin_password" not in scrubbed
    assert "ADMIN_PASSWORD_HASH" not in scrubbed
    assert "calendar_feed_token" not in scrubbed
    imap = scrubbed["email_imap_config"]
    assert imap["email"] == "user@example.com"
    assert "app_password" not in imap
    assert imap["nested_list"][0] == {"host": "imap.gmail.com"}
    assert imap["nested_list"][1] == {"port": 993}


def test_verify_calendar_token_constant_time(monkeypatch):
    monkeypatch.setenv("OMNIDASH_CALENDAR_TOKEN", "secret-cal-token-xyz")
    assert verify_calendar_token("secret-cal-token-xyz") is True
    assert verify_calendar_token("  secret-cal-token-xyz ") is True
    assert verify_calendar_token("wrong-token") is False
    assert verify_calendar_token("") is False
    assert verify_calendar_token(None) is False

    # Fail closed when explicitly empty and allow_unconfigured=False
    monkeypatch.setenv("OMNIDASH_CALENDAR_TOKEN", "")
    assert verify_calendar_token("anything", allow_unconfigured=False) is False
    assert verify_calendar_token("", allow_unconfigured=True) is True


def test_verify_admin_password_hashes_and_plain(monkeypatch):
    monkeypatch.setenv("OMNIDASH_ADMIN_PASSWORD", "super-strong-pass")
    assert verify_admin_password("super-strong-pass") is True
    assert verify_admin_password("wrong-pass") is False
    assert verify_admin_password("") is False
    assert verify_admin_password(None) is False

    scrypt_hash = generate_password_hash("hashed-secret")
    assert verify_admin_password("hashed-secret", expected=scrypt_hash) is True
    assert verify_admin_password("wrong", expected=scrypt_hash) is False


def test_production_admin_password_fail_closed(monkeypatch, tmp_path):
    empty_env = tmp_path / "empty.env"
    empty_env.write_text("", encoding="utf-8")
    monkeypatch.setenv("OMNIDASH_V2_ENV_FILE", str(empty_env))
    monkeypatch.setenv("OMNIDASH_ENV", "production")

    monkeypatch.delenv("OMNIDASH_ADMIN_PASSWORD", raising=False)
    with pytest.raises(RuntimeError, match="OMNIDASH_ADMIN_PASSWORD"):
        config_mod.get_settings()

    monkeypatch.setenv("OMNIDASH_ADMIN_PASSWORD", "")
    with pytest.raises(RuntimeError, match="OMNIDASH_ADMIN_PASSWORD"):
        config_mod.get_settings()

    monkeypatch.setenv("OMNIDASH_ADMIN_PASSWORD", "dev-insecure-admin-pass")
    with pytest.raises(RuntimeError, match="OMNIDASH_ADMIN_PASSWORD"):
        config_mod.get_settings()

    monkeypatch.setenv("OMNIDASH_ADMIN_PASSWORD", "real-prod-password-999")
    s = config_mod.get_settings()
    assert s.ADMIN_PASSWORD == "real-prod-password-999"


def test_is_tailscale_or_local_and_extra_cidrs(monkeypatch):
    assert is_tailscale_or_local("127.0.0.1") is True
    assert is_tailscale_or_local("::1") is True
    assert is_tailscale_or_local("::ffff:127.0.0.1") is True
    assert is_tailscale_or_local("100.64.0.1") is True
    assert is_tailscale_or_local("100.110.99.78") is True
    assert is_tailscale_or_local("100.127.255.254") is True
    assert is_tailscale_or_local("::ffff:100.100.1.2") is True
    assert is_tailscale_or_local("fd7a:115c:a1e0::1") is True
    assert is_tailscale_or_local("fd7a:115c:a1e0::1%tailscale0") is True

    assert is_tailscale_or_local("8.8.8.8") is False
    assert is_tailscale_or_local("203.0.113.10") is False
    assert is_tailscale_or_local("192.168.1.50") is False
    assert is_tailscale_or_local("::ffff:8.8.8.8") is False
    assert is_tailscale_or_local("fe80::1%eth0") is False
    assert is_tailscale_or_local("") is False
    assert is_tailscale_or_local("not-an-ip") is False

    # testclient MUST be rejected unless explicitly allowed
    assert is_tailscale_or_local("testclient") is False
    assert is_tailscale_or_local("testclient", allow_testclient=True) is True

    monkeypatch.setenv("OMNIDASH_ALLOWED_CIDRS", "10.88.0.0/16")
    assert is_tailscale_or_local("10.88.4.5") is True


def test_is_allowed_origin_and_cors_regex(monkeypatch):
    import re

    regex = re.compile(build_cors_origin_regex())
    assert regex.match("http://localhost:5173")
    assert regex.match("http://127.0.0.1:5001")
    assert regex.match("http://[::1]:5173")
    assert regex.match("http://100.110.99.78:5001")
    assert regex.match("https://[fd7a:115c:a1e0::1]:8443")
    assert not regex.match("https://evil.com")
    assert not regex.match("http://100.128.0.1:5001")
    assert not regex.match("null")

    assert is_allowed_origin("http://localhost:5173", "127.0.0.1:5001") is True
    assert is_allowed_origin("http://100.110.99.78:5001", "127.0.0.1:5001") is True
    assert is_allowed_origin("https://evil.com", "127.0.0.1:5001") is False
    assert is_allowed_origin("null", "127.0.0.1:5001") is False
    assert is_allowed_origin("", "127.0.0.1:5001") is False

    monkeypatch.setenv("OMNIDASH_ALLOWED_ORIGINS", "https://dash.example.ts.net")
    assert is_allowed_origin("https://dash.example.ts.net", "127.0.0.1:5001") is True
    assert is_allowed_origin("http://dash.example.ts.net", "127.0.0.1:5001") is False

    import v2.backend.core.security as sec_mod
    monkeypatch.setattr(sec_mod, "get_local_tailscale_hosts", lambda: frozenset({"dashboard.tail11e35e.ts.net", "dashboard"}))
    assert is_allowed_origin("https://dashboard.tail11e35e.ts.net", "dashboard.tail11e35e.ts.net") is True
    assert is_allowed_origin("http://dashboard:5000", "dashboard:5000") is True
    assert is_allowed_origin("https://attacker.other.ts.net", "dashboard.tail11e35e.ts.net") is False


def test_cors_preflight_blocks_evil_and_allows_local_and_tailscale(isolated_client):
    client, _ = isolated_client

    res_ok = client.options(
        "/api/v2/vitals",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert res_ok.status_code == 200
    assert res_ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert res_ok.headers.get("access-control-allow-origin") != "*"

    res_ts = client.options(
        "/api/v2/vitals",
        headers={
            "Origin": "http://100.110.99.78:5001",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert res_ts.status_code == 200
    assert res_ts.headers.get("access-control-allow-origin") == "http://100.110.99.78:5001"

    res_evil = client.options(
        "/api/v2/vitals",
        headers={
            "Origin": "https://evil.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in res_evil.headers


def test_funnel_and_xff_and_csrf_http_enforcement(isolated_client):
    client, _ = isolated_client

    # Tailscale Funnel rejected with 403
    res_funnel = client.get("/healthz", headers={"Tailscale-Funnel-Request": "true"})
    assert res_funnel.status_code == 403
    assert res_funnel.json()["status"] == "error"

    # Untrusted X-Forwarded-For rejected with 403
    res_xff = client.get("/healthz", headers={"X-Forwarded-For": "203.0.113.10"})
    assert res_xff.status_code == 403

    # Cross-site POST / PATCH / DELETE / PUT rejected by CSRF
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        res_csrf = client.request(
            method,
            "/api/v2/deadlines",
            headers={"Origin": "https://evil.com"},
            json={"title": "csrf"},
        )
        assert res_csrf.status_code == 403
        assert "CSRF" in res_csrf.json()["message"]

    # Null origin and evil Referer rejected
    res_null = client.post("/api/v2/deadlines", headers={"Origin": "null"}, json={})
    assert res_null.status_code == 403
    res_ref = client.post(
        "/api/v2/deadlines",
        headers={"Referer": "https://attacker.example/exploit.html"},
        json={},
    )
    assert res_ref.status_code == 403


@pytest.mark.asyncio
async def test_asgi_perimeter_rejects_public_client_ip_and_websocket():
    async def dummy_app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok", "more_body": False})

    middleware = SecurityPerimeterMiddleware(dummy_app)

    # HTTP from public IP -> 403
    http_messages: List[Dict[str, Any]] = []

    async def http_receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def http_send(msg):
        http_messages.append(msg)

    await middleware(
        {
            "type": "http",
            "method": "GET",
            "path": "/healthz",
            "headers": [(b"host", b"127.0.0.1:5001")],
            "client": ("203.0.113.10", 44444),
        },
        http_receive,
        http_send,
    )
    assert http_messages[0]["status"] == 403

    # WebSocket from public IP -> close 1008
    ws_messages: List[Dict[str, Any]] = []

    async def ws_receive():
        return {"type": "websocket.connect"}

    async def ws_send(msg):
        ws_messages.append(msg)

    await middleware(
        {
            "type": "websocket",
            "path": "/ws/live",
            "headers": [(b"host", b"127.0.0.1:5001")],
            "client": ("203.0.113.10", 44444),
        },
        ws_receive,
        ws_send,
    )
    assert ws_messages[0]["type"] == "websocket.close"
    assert ws_messages[0]["code"] == 1008


def test_websocket_funnel_and_evil_origin_rejected(isolated_client):
    client, _ = isolated_client

    with pytest.raises(WebSocketDisconnect) as exc_funnel:
        with client.websocket_connect("/ws/live", headers={"Tailscale-Funnel-Request": "1"}):
            pass
    assert exc_funnel.value.code == 1008

    with pytest.raises(WebSocketDisconnect) as exc_origin:
        with client.websocket_connect("/ws/live", headers={"Origin": "https://evil.com"}):
            pass
    assert exc_origin.value.code == 1008


def test_security_headers_and_vault_sandbox_csp_preserved(isolated_client):
    client, ext_vault = isolated_client

    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "SAMEORIGIN"
    assert res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert res.headers.get("content-security-policy") == DEFAULT_CSP

    # Vault raw file endpoint must keep its stricter sandbox CSP
    sample = ext_vault / "hello.txt"
    sample.write_text("hello vault", encoding="utf-8")
    res_vault = client.get("/vault/hello.txt")
    assert res_vault.status_code == 200
    assert res_vault.headers.get("x-content-type-options") == "nosniff"
    assert res_vault.headers.get("content-security-policy") == "sandbox; default-src 'none';"


def test_request_body_size_cap_413_header_and_streaming(isolated_client, monkeypatch):
    client, _ = isolated_client

    # Content-Length exceeding default 50 MB -> immediate 413
    res_cl = client.post(
        "/api/v2/deadlines",
        headers={
            "Origin": "http://testserver",
            "Content-Length": str(50 * 1024 * 1024 + 1),
            "Content-Type": "application/json",
        },
        content=b"{}",
    )
    assert res_cl.status_code == 413
    assert "50 MB" in res_cl.json()["message"]

    # Streaming ASGI check with smaller MAX_CONTENT_LENGTH and no Content-Length header
    monkeypatch.setenv("OMNIDASH_MAX_CONTENT_LENGTH", "64")

    async def echo_app(scope, receive, send):
        while True:
            msg = await receive()
            if not msg.get("more_body", False):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok", "more_body": False})

    wrapped = SecurityPerimeterMiddleware(echo_app)

    async def _run_streaming():
        chunks = [b"a" * 40, b"b" * 40]
        sent: List[Dict[str, Any]] = []

        async def recv():
            if chunks:
                body = chunks.pop(0)
                return {"type": "http.request", "body": body, "more_body": bool(chunks)}
            return {"type": "http.request", "body": b"", "more_body": False}

        async def snd(msg):
            sent.append(msg)

        await wrapped(
            {
                "type": "http",
                "method": "POST",
                "path": "/upload",
                "headers": [
                    (b"host", b"127.0.0.1:5001"),
                    (b"origin", b"http://127.0.0.1:5001"),
                ],
                "client": ("127.0.0.1", 50000),
            },
            recv,
            snd,
        )
        return sent

    import asyncio

    sent_msgs = asyncio.run(_run_streaming())
    assert sent_msgs[0]["status"] == 413


def test_spa_path_traversal_blocked(isolated_client):
    client, _ = isolated_client

    # Percent-encoded slashes reach serve_spa unnormalized and must be rejected with 403
    res_encoded = client.get("/..%2F..%2Fv2%2F.env")
    assert res_encoded.status_code == 403
    assert "OMNIDASH_V2_FERNET_KEY" not in res_encoded.text

    res_assets_encoded = client.get("/assets/..%2F..%2F..%2Fv2%2F.env")
    assert res_assets_encoded.status_code in (403, 404)
    assert "OMNIDASH_V2_FERNET_KEY" not in res_assets_encoded.text

    # Double-slash leading path must never escape FRONTEND_DIST to /etc/passwd
    res_double_slash = client.get("//etc/passwd")
    assert "root:x:0:0:" not in res_double_slash.text

    # Unnormalized dotfile/dot-segment path never leaks .env
    res_normalized = client.get("/assets/../../v2/.env")
    assert "OMNIDASH_V2_FERNET_KEY" not in res_normalized.text


def test_sec_fetch_site_blocks_cross_site_get_except_oauth_callback(isolated_client):
    client, _ = isolated_client

    # Cross-site GET on API or calendar feed is blocked
    res_api = client.get("/api/v2/vitals", headers={"Sec-Fetch-Site": "cross-site"})
    assert res_api.status_code == 403
    assert "Sec-Fetch-Site" in res_api.json()["message"]

    res_cal = client.get("/calendar.ics", headers={"Sec-Fetch-Site": "cross-site"})
    assert res_cal.status_code == 403

    # Same-origin GET succeeds cleanly
    res_same = client.get("/api/v2/vitals", headers={"Sec-Fetch-Site": "same-origin"})
    assert res_same.status_code == 200

    # Top-level OAuth navigation callback from Google is permitted past Sec-Fetch-Site check
    res_oauth = client.get(
        "/api/v2/integrations/google/callback?error=access_denied",
        headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"},
        follow_redirects=False,
    )
    assert res_oauth.status_code in (302, 307)


def test_session_cookie_auth_enforced_with_admin_password(isolated_client, monkeypatch):
    client, _ = isolated_client
    monkeypatch.setenv("OMNIDASH_ADMIN_PASSWORD", "test-single-user-pass-99")
    monkeypatch.setenv("OMNIDASH_REQUIRE_SESSION", "1")

    # Status reports auth_required=True and unauthenticated initially
    st_before = client.get("/api/v2/auth/status")
    assert st_before.status_code == 200
    assert st_before.json()["auth_required"] is True
    assert st_before.json()["authenticated"] is False

    # Protected API & Vault reject unauthenticated GET with 401
    res_unauth = client.get("/api/v2/vitals")
    assert res_unauth.status_code == 401
    assert res_unauth.json()["auth_required"] is True

    # Invalid password rejected
    bad_login = client.post(
        "/api/v2/auth/login",
        headers={"Origin": "http://127.0.0.1:5000"},
        json={"password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    # Valid OMNIDASH_ADMIN_PASSWORD sets signed HttpOnly cookie & unlocks API
    ok_login = client.post(
        "/api/v2/auth/login",
        headers={"Origin": "http://127.0.0.1:5000"},
        json={"password": "test-single-user-pass-99"},
    )
    assert ok_login.status_code == 200
    assert "omnidash_session" in client.cookies

    res_authed = client.get("/api/v2/vitals")
    assert res_authed.status_code == 200

    # Logout clears cookie and re-locks protected endpoints
    res_logout = client.post(
        "/api/v2/auth/logout",
        headers={"Origin": "http://127.0.0.1:5000"},
    )
    assert res_logout.status_code == 200
    res_relocked = client.get("/api/v2/vitals")
    assert res_relocked.status_code == 401
