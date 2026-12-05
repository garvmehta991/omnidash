"""Tier 1 Feature Coverage — F10: Security Perimeter, Auth/CSRF/CORS, XSS & Secrets (8 tests)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import httpx
import psycopg

from v2.tests.e2e.conftest import to_asyncpg_dsn
from v2.tests.e2e.helpers import assertions, fixtures_data
from v2.tests.e2e.tier1 import now_ist

if TYPE_CHECKING:
    from playwright.sync_api import Page


def _fetch_imap_config_row(db_url: str) -> Any:
    with psycopg.connect(to_asyncpg_dsn(db_url)) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT value FROM system_config WHERE key = 'email_imap_config'")
            row = cur.fetchone()
            return row[0] if row else None


def _seed_xss_inbox(db_url: str, html_body: str) -> None:
    now_iso = now_ist().isoformat()
    with psycopg.connect(to_asyncpg_dsn(db_url)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO inbox_items (
                    id, msg_id, subject, sender, snippet, status,
                    created_at, updated_at, body, category, confidence, html_body, attachments
                )
                VALUES (%s, %s, %s, %s, %s, 'pending', %s, %s, %s, 'academic', 'high', %s, '[]'::jsonb)
                ON CONFLICT (id) DO UPDATE SET html_body = EXCLUDED.html_body
                """,
                (
                    "inbox-xss-t1",
                    "<xss-t1@iitr.ac.in>",
                    "XSS Test Email",
                    "attacker@example.com",
                    "Preview snippet",
                    now_iso,
                    now_iso,
                    "Plain fallback",
                    html_body,
                ),
            )
        conn.commit()


def test_t1_f10_01_cors_origin_allowlist_enforcement(
    raw_client: httpx.Client,
) -> None:
    """T1-F10-01: CORS rejects evil origins and allows explicit localhost/Tailnet origins."""
    evil_origin = "https://evil.example.com"
    evil_opt = raw_client.options(
        "/api/v2/vitals",
        headers={
            "Origin": evil_origin,
            "Access-Control-Request-Method": "GET",
        },
    )
    acao_evil = evil_opt.headers.get("access-control-allow-origin", "")
    assert acao_evil != evil_origin and acao_evil != "*"

    evil_get = raw_client.get("/api/v2/vitals", headers={"Origin": evil_origin})
    assert evil_get.headers.get("access-control-allow-origin", "") not in (evil_origin, "*")

    good_origin = "http://127.0.0.1:5173"
    good_get = raw_client.get("/api/v2/vitals", headers={"Origin": good_origin})
    assert good_get.status_code == 200
    assert good_get.headers.get("access-control-allow-origin") == good_origin


def test_t1_f10_02_tailscale_localhost_ip_perimeter_and_funnel_block(
    raw_client: httpx.Client,
) -> None:
    """T1-F10-02: Tailscale Funnel header and non-Tailnet IPs receive 403; Tailnet CGNAT passes."""
    funnel_resp = raw_client.get(
        "/api/v2/vitals",
        headers={"Tailscale-Funnel-Request": "1"},
    )
    assert funnel_resp.status_code == 403

    public_ip_resp = raw_client.get(
        "/api/v2/vitals",
        headers={"X-Forwarded-For": "203.0.113.5"},
    )
    assert public_ip_resp.status_code == 403

    tailnet_resp = raw_client.get(
        "/api/v2/vitals",
        headers={"X-Forwarded-For": "100.64.0.5"},
    )
    assert tailnet_resp.status_code == 200


def test_t1_f10_03_csrf_origin_referer_validation_on_mutations(
    raw_client: httpx.Client,
    api_client: httpx.Client,
) -> None:
    """T1-F10-03: Cross-site Origin/Referer on mutating endpoints returns 403 with zero mutation."""
    bad_headers = {"Origin": "https://attacker.site"}
    assert raw_client.post(
        "/api/v2/deadlines",
        json=fixtures_data.make_deadline(title="CSRF Deadline"),
        headers=bad_headers,
    ).status_code == 403

    assert raw_client.post(
        "/api/v2/timetable/events",
        json=fixtures_data.make_timetable_event(title="CSRF Slot"),
        headers={"Referer": "https://attacker.site/csrf.html"},
    ).status_code == 403

    assert raw_client.post(
        "/api/v2/vault/mkdir",
        json={"path": "csrf_dir"},
        headers=bad_headers,
    ).status_code == 403

    assert "CSRF Deadline" not in api_client.get("/api/v2/deadlines").text


def test_t1_f10_04_strict_csp_and_security_headers(
    api_client: httpx.Client,
) -> None:
    """T1-F10-04: Security headers & strict CSP apply to HTML, API, and sandboxed Vault SVG."""
    svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="5"/></svg>'
    up_resp = api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("test.svg", svg_bytes, "image/svg+xml")},
        data={"folder": ""},
    )
    assert up_resp.status_code in (200, 201), up_resp.text

    for path in ("/", "/api/v2/vitals"):
        resp = api_client.get(path)
        assert resp.status_code == 200
        assert resp.headers.get("x-content-type-options") == "nosniff"
        assert resp.headers.get("x-frame-options") == "SAMEORIGIN"
        assert resp.headers.get("referrer-policy")
        csp = resp.headers.get("content-security-policy", "")
        assert csp and "unsafe-eval" not in csp
        assert "fonts.googleapis.com" not in csp and "cdn.jsdelivr.net" not in csp

    svg_resp = api_client.get("/vault/test.svg")
    assert svg_resp.status_code == 200
    assert svg_resp.headers.get("x-content-type-options") == "nosniff"
    svg_csp = svg_resp.headers.get("content-security-policy", "").lower()
    assert "sandbox" in svg_csp and "default-src 'none'" in svg_csp


def test_t1_f10_05_authenticated_calendar_ics_feed(
    api_client: httpx.Client,
    e2e_server: dict[str, Any],
) -> None:
    """T1-F10-05: /calendar.ics rejects missing/invalid token and serves VCALENDAR on valid token."""
    no_tok = api_client.get("/calendar.ics")
    assert no_tok.status_code in (401, 403)

    bad_tok = api_client.get("/calendar.ics?token=wrong-token-value")
    assert bad_tok.status_code in (401, 403)

    ok_resp = api_client.get(f"/calendar.ics?token={e2e_server['cal_token']}")
    assert ok_resp.status_code == 200
    assert "text/calendar" in ok_resp.headers.get("content-type", "").lower()
    assert "BEGIN:VCALENDAR" in ok_resp.text


def test_t1_f10_06_encrypted_imap_credentials_and_no_secret_leaks(
    api_client: httpx.Client,
    e2e_db_url: str,
) -> None:
    """T1-F10-06: IMAP app_password stored with enc:v1: ciphertext and scrubbed from APIs."""
    plaintext_pw = "e2e-imap-secret-16ch"
    cfg_resp = api_client.post(
        "/api/v2/inbox/config",
        json={
            "email": "student@iitr.ac.in",
            "imap_host": "imap.gmail.com",
            "imap_port": 993,
            "app_password": plaintext_pw,
        },
    )
    assert cfg_resp.status_code in (200, 201), cfg_resp.text
    assert plaintext_pw not in cfg_resp.text

    stored = _fetch_imap_config_row(e2e_db_url)
    if isinstance(stored, str):
        stored = json.loads(stored)
    assert isinstance(stored, dict), f"Expected email_imap_config row in Postgres, got {stored!r}"
    enc_pw = stored.get("app_password", "")
    assert isinstance(enc_pw, str) and enc_pw.startswith("enc:v1:")
    assert plaintext_pw not in enc_pw

    for endpoint, method, body in (
        ("/api/v2/config", "GET", None),
        ("/api/v2/profile/cp", "GET", None),
        ("/api/v2/profile/edit", "POST", {"display_name": "Safe Name"}),
    ):
        resp = (
            api_client.get(endpoint)
            if method == "GET"
            else api_client.post(endpoint, json=body)
        )
        assert resp.status_code == 200, resp.text
        for forbidden in (plaintext_pw, "enc:v1:", "admin_password", "admin_password_hash", "fernet_key"):
            assert forbidden not in resp.text, f"Sensitive marker {forbidden!r} leaked by {endpoint}"


def test_t1_f10_07_xss_neutralization_across_inbox_timetable_projects_vault(
    page: Page,
    api_client: httpx.Client,
    e2e_db_url: str,
    local_probe_server: dict[str, str],
) -> None:
    """T1-F10-07: XSS vectors in Inbox, Timetable, Projects, and Vault MD never execute."""
    vectors = fixtures_data.make_xss_payloads()

    _seed_xss_inbox(e2e_db_url, vectors["html_xss"])
    api_client.post(
        "/api/v2/timetable/events",
        json=fixtures_data.make_timetable_event(title=vectors["img_onerror"]),
    )
    api_client.post(
        "/api/v2/projects",
        json=fixtures_data.make_project(
            local_probe_server["base_url"],
            name="XSS Probe",
            description=vectors["script_tag"],
        ),
    )
    api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("xss_note.md", vectors["markdown_xss"].encode("utf-8"), "text/markdown")},
        data={"folder": ""},
    )

    page.goto("/", wait_until="networkidle")
    assertions.assert_no_xss(page)

    inbox_row = page.locator("#section-inbox").get_by_text("XSS Test Email").first
    if inbox_row.count() > 0 and inbox_row.is_visible():
        inbox_row.click()
        assertions.assert_no_xss(page)
        page.keyboard.press("Escape")

    page.goto("/profile", wait_until="networkidle")
    page.locator(".od-tabs").get_by_text("Projects").first.click()
    assertions.assert_no_xss(page)

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("xss_note.md").first.click()
    assertions.assert_no_xss(page)


def test_t1_f10_08_spa_path_traversal_and_static_serve_guard(
    api_client: httpx.Client,
) -> None:
    """T1-F10-08: Path traversal attempts never leak system or backend files."""
    for bad_path in (
        "/..%2f..%2fetc/passwd",
        "/assets/../../backend/core/config.py",
        "/%2e%2e/%2e%2e/v2/.env",
    ):
        resp = api_client.get(bad_path)
        assert resp.status_code in (200, 400, 403, 404)
        body = resp.text
        assert "root:x:0:0" not in body
        assert "OMNIDASH_V2_FERNET_KEY" not in body
        assert "class Settings" not in body
