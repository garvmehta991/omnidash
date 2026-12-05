"""Tier 2 Boundary & Corner-Case Tests: F8 (Vault/Zip, 7), F9 (Reader, 6), F10 (Security, 8).

Opaque-box E2E tests verifying Vault root-wipe/traversal/symlink/zip-slip/dotfile/
>50MB/protected-folder/FTS-SQL-char boundaries, multi-format reader fallback on
malformed JSON/CSV, HTML/SVG/MD XSS neutralization, 0-byte & large files, corrupt
PDF graceful failure, Unicode filenames, and full HTTP security perimeter checks.
"""

from __future__ import annotations

import io
from pathlib import Path
import re
import subprocess
import sys
import urllib.parse
import zipfile
from typing import Any

import httpx

from v2.tests.e2e.helpers.assertions import (
    assert_no_horizontal_overflow,
    assert_no_xss,
)
from v2.tests.e2e.helpers.fixtures_data import make_xss_payloads


# ---------------------------------------------------------------------------
# F8 Boundaries: Vault Path, Upload & Zip Edge Cases (7 tests)
# ---------------------------------------------------------------------------


def test_t2_f8_01_root_wipe_and_traversal_attacks_blocked(
    api_client: httpx.Client,
) -> None:
    """T2-F8-01: DELETE ?path=. / / / .. traversal and %2e%2e%2f traversal are blocked (400/403)."""
    up = api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("keep_me.txt", b"vital vault data", "text/plain")},
    )
    assert up.status_code in {200, 201}, up.text

    for bad_path in (".", "/", "", "../../etc/passwd", "../outside", "%2e%2e%2fetc%2fpasswd"):
        del_resp = api_client.delete(
            "/api/v2/vault/file",
            params={"path": bad_path},
        )
        assert del_resp.status_code in {400, 403, 422}, (
            f"DELETE path={bad_path!r} returned {del_resp.status_code}: {del_resp.text}"
        )

        get_resp = api_client.get(
            "/api/v2/vault/file",
            params={"path": bad_path},
        )
        assert get_resp.status_code in {400, 403, 404, 422}, get_resp.text

    assert api_client.post("/api/v2/vault/mkdir", json={"path": "../outside"}).status_code in {400, 403, 422}
    assert api_client.post(
        "/api/v2/vault/rename",
        json={"old_path": "keep_me.txt", "new_path": "../evil.txt"},
    ).status_code in {400, 403, 422}
    assert api_client.post(
        "/api/v2/vault/move",
        json={"src": "keep_me.txt", "dst": "../../evil.txt"},
    ).status_code in {400, 403, 422}

    check_keep = api_client.get("/api/v2/vault/file", params={"path": "keep_me.txt"})
    assert check_keep.status_code == 200, "Vault file was wiped or lost after traversal tests!"


def test_t2_f8_02_symlink_escape_inside_vault_blocked(
    api_client: httpx.Client,
    isolated_paths: dict[str, Path],
) -> None:
    """T2-F8-02: Symlinks escaping vault root are rejected across file preview, delete, zip, and /vault/."""
    outside_secret = isolated_paths["root"] / "outside_secret.txt"
    outside_secret.write_text("TOP_SECRET_OUTSIDE_VAULT", encoding="utf-8")

    for vault_dir in (isolated_paths["ext_vault"], isolated_paths["local_vault"]):
        link_path = vault_dir / "escape.txt"
        if not link_path.exists() and not link_path.is_symlink():
            link_path.symlink_to(outside_secret)

    for resp in (
        api_client.get("/api/v2/vault/file", params={"path": "escape.txt"}),
        api_client.delete("/api/v2/vault/file", params={"path": "escape.txt"}),
        api_client.get("/vault/escape.txt"),
    ):
        assert resp.status_code in {400, 403, 404}, resp.text
        assert "TOP_SECRET_OUTSIDE_VAULT" not in resp.text

    zip_resp = api_client.get("/api/v2/vault/download-folder", params={"path": "."})
    assert zip_resp.status_code in {200, 400, 403}
    if zip_resp.status_code == 200 and zip_resp.headers.get("content-type", "").startswith("application/zip"):
        with zipfile.ZipFile(io.BytesIO(zip_resp.content), "r") as zf:
            assert "escape.txt" not in zf.namelist()


def test_t2_f8_03_zip_slip_folder_upload_and_safe_zip_download(
    api_client: httpx.Client,
    isolated_paths: dict[str, Path],
) -> None:
    """T2-F8-03: Traversal relative paths in upload-folder are blocked; download-folder emits clean zip."""
    slip_resp = api_client.post(
        "/api/v2/vault/upload-folder",
        files=[
            ("files", ("../../evil_slip.txt", b"pwned", "text/plain")),
            ("files", ("sub/../../evil2.md", b"pwned2", "text/markdown")),
        ],
        data={"paths": ["../../evil_slip.txt", "sub/../../evil2.md"]},
    )
    assert slip_resp.status_code in {400, 403, 422}, slip_resp.text
    assert not (isolated_paths["root"] / "evil_slip.txt").exists()
    assert not (isolated_paths["root"] / "evil2.md").exists()

    ok_resp = api_client.post(
        "/api/v2/vault/upload-folder",
        files=[("files", ("SafeDir/note.md", b"# Safe Note\n", "text/markdown"))],
        data={"paths": ["SafeDir/note.md"]},
    )
    assert ok_resp.status_code in {200, 201}, ok_resp.text

    dl = api_client.get("/api/v2/vault/download-folder", params={"path": "SafeDir"})
    assert dl.status_code == 200, dl.text
    with zipfile.ZipFile(io.BytesIO(dl.content), "r") as zf:
        names = zf.namelist()
        assert names
        assert all(".." not in n and not n.startswith("/") for n in names)


def test_t2_f8_04_dotfiles_and_extensionless_uploads_rejected(
    api_client: httpx.Client,
) -> None:
    """T2-F8-04: Dotfiles (.env, .htaccess, .git/config) and extensionless files (Makefile, README) are rejected."""
    for bad_name in (".env", ".htaccess", ".git/config", "Makefile", "README"):
        resp = api_client.post(
            "/api/v2/vault/upload",
            files={"file": (bad_name, b"SECRET=123\n", "text/plain")},
        )
        assert resp.status_code in {400, 403, 422}, (
            f"Expected 400/403/422 for upload {bad_name!r}, got {resp.status_code}"
        )


def test_t2_f8_05_oversized_upload_over_50mb_rejected(
    api_client: httpx.Client,
) -> None:
    """T2-F8-05: Uploading >50 MB fails cleanly with 413/400 without crashing the server."""
    oversized = b"A" * (51 * 1024 * 1024)
    resp = api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("huge.txt", oversized, "text/plain")},
        timeout=30.0,
    )
    assert resp.status_code in {400, 413}, f"Expected 413/400 for 51MB upload, got {resp.status_code}"
    assert api_client.get("/healthz").status_code == 200


def test_t2_f8_06_empty_folder_zip_and_protected_root_folders_delete_blocked(
    api_client: httpx.Client,
) -> None:
    """T2-F8-06: Empty folder zip returns deterministic non-500; Class Work/Courses deletion rejected."""
    mk = api_client.post("/api/v2/vault/mkdir", json={"path": "EmptyDir"})
    assert mk.status_code in {200, 201}, mk.text

    dl = api_client.get("/api/v2/vault/download-folder", params={"path": "EmptyDir"})
    assert dl.status_code in {200, 400}, dl.text
    if dl.status_code == 200:
        with zipfile.ZipFile(io.BytesIO(dl.content), "r") as zf:
            assert zf.namelist() == []

    for protected in ("Class Work", "Courses"):
        api_client.post("/api/v2/vault/mkdir", json={"path": protected})
        del_resp = api_client.delete("/api/v2/vault/file", params={"path": protected})
        assert del_resp.status_code in {400, 403}, (
            f"Protected folder {protected!r} deletion returned {del_resp.status_code}"
        )


def test_t2_f8_07_directory_preview_400_and_fts_special_chars_safe(
    api_client: httpx.Client,
) -> None:
    """T2-F8-07: Previewing a directory returns 400 (not 500); FTS punctuation/SQLi strings return 200."""
    api_client.post("/api/v2/vault/mkdir", json={"path": "NotesDir"})
    dir_prev = api_client.get("/api/v2/vault/file", params={"path": "NotesDir"})
    assert dir_prev.status_code == 400, f"Expected 400 for directory preview, got {dir_prev.status_code}"

    for query in ("", "' OR 1=1 --", "C++ & O(n log n) 'test'"):
        search_resp = api_client.get("/api/v2/vault/search", params={"q": query})
        assert search_resp.status_code == 200, (
            f"FTS query {query!r} failed with {search_resp.status_code}: {search_resp.text}"
        )


# ---------------------------------------------------------------------------
# F9 Boundaries: Multi-Format File Reader Edge Cases (6 tests)
# ---------------------------------------------------------------------------


def test_t2_f9_01_malformed_json_and_ragged_csv_fallback_no_crash(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F9-01: Malformed JSON & ragged CSV render safe raw fallback + warning without React crash."""
    assert api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("broken.json", b'{"broken": [1, 2,', "application/json")},
    ).status_code in {200, 201}
    assert api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("ragged.csv", b'A,B,C\n1,"unclosed\n2,3,4,5\n', "text/csv")},
    ).status_code in {200, 201}

    page.goto("/vault", wait_until="networkidle")
    for fname in ("broken.json", "ragged.csv"):
        page.get_by_text(fname).first.click()
        reader = page.locator(".preview-modal-container, .omni-reader-container, [role='dialog']").first
        assert reader.is_visible()
        assert len(reader.inner_text().strip()) > 0
        page.keyboard.press("Escape")

    assert not page.page_errors, f"Malformed JSON/CSV crashed UI: {page.page_errors}"


def test_t2_f9_02_malicious_html_and_svg_xss_sandboxed(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F9-02: Malicious HTML/SVG served with sandbox CSP & rendered safely without XSS execution."""
    xss = make_xss_payloads()
    assert api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("evil.html", xss["html_xss"].encode("utf-8"), "text/html")},
    ).status_code in {200, 201}
    assert api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("evil.svg", xss["svg_onload"].encode("utf-8"), "image/svg+xml")},
    ).status_code in {200, 201}

    for fname in ("evil.html", "evil.svg"):
        raw = api_client.get(f"/vault/{fname}")
        assert raw.status_code == 200
        csp = raw.headers.get("content-security-policy", "").lower()
        assert "sandbox" in csp or "default-src 'none'" in csp, f"Weak CSP on /vault/{fname}: {csp!r}"
        assert raw.headers.get("x-content-type-options", "").lower() == "nosniff"

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("evil.html").first.click()
    iframe = page.locator("iframe[sandbox='']").first
    assert iframe.is_visible(), "HTML preview must use empty sandbox attribute <iframe sandbox=''>"
    assert_no_xss(page)
    page.keyboard.press("Escape")

    page.get_by_text("evil.svg").first.click()
    assert_no_xss(page)


def test_t2_f9_03_malicious_markdown_xss_neutralized_by_dompurify(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F9-03: DOMPurify strips javascript: links, <svg onload>, and <img onerror> in Markdown."""
    xss = make_xss_payloads()
    md_payload = (
        f"{xss['markdown_xss']}\n\n"
        f"{xss['svg_onload']}\n\n"
        "[Click Me](javascript:window.__xss4=4)\n"
    ).encode("utf-8")
    assert api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("xss_md.md", md_payload, "text/markdown")},
    ).status_code in {200, 201}

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("xss_md.md").first.click()
    from playwright.sync_api import expect

    expect(page.get_by_text("Safe Heading").first).to_be_visible()
    bad_attrs = page.evaluate(
        """() => ({
            handlers: document.querySelectorAll('[onload],[onerror],[onclick]').length,
            jsLinks: Array.from(document.querySelectorAll('a[href]'))
                .filter(a => (a.getAttribute('href') || '').trim().toLowerCase().startsWith('javascript:')).length,
        })"""
    )
    assert bad_attrs["handlers"] == 0, bad_attrs
    assert bad_attrs["jsLinks"] == 0, bad_attrs
    assert_no_xss(page)


def test_t2_f9_04_empty_zero_byte_and_large_text_file_preview(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F9-04: 0-byte .md and >5MB .log files render safely without browser freeze or overflow."""
    assert api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("empty.md", b"", "text/markdown")},
    ).status_code in {200, 201}
    big_log = b"INFO worker heartbeat ok 0123456789\n" * 160_000  # ~5.7 MB
    assert api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("big_log.log", big_log, "text/plain")},
    ).status_code in {200, 201}

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("empty.md").first.click()
    assert page.locator(".preview-modal-container, .omni-reader-container, [role='dialog']").first.is_visible()
    page.keyboard.press("Escape")

    page.get_by_text("big_log.log").first.click()
    assert page.locator(".preview-modal-container, .omni-reader-container, [role='dialog']").first.is_visible()
    assert not page.page_errors
    assert_no_horizontal_overflow(page)


def test_t2_f9_05_corrupt_pdf_fails_gracefully_in_omnireader(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F9-05: Corrupt PDF header opens OmniReader error fallback with download link and no crash."""
    assert api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("corrupt.pdf", b"%PDF-broken-not-valid-xref\n", "application/pdf")},
    ).status_code in {200, 201}

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("corrupt.pdf").first.click()
    modal = page.locator(".omni-reader-container, .preview-modal-container, [role='dialog']").first
    assert modal.is_visible()
    assert "error" in modal.inner_text().lower() or "failed" in modal.inner_text().lower() or (
        modal.get_by_role("link", name=re.compile(r"download", re.IGNORECASE))
        .or_(modal.get_by_role("button", name=re.compile(r"download", re.IGNORECASE)))
        .count()
        >= 1
    )
    assert not page.page_errors


def test_t2_f9_06_unicode_and_special_chars_filename_roundtrip(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F9-06: Filenames with spaces, parens, brackets, and Greek Unicode roundtrip cleanly."""
    fname = "notes (v2) [αβ].md"
    assert api_client.post(
        "/api/v2/vault/upload",
        files={"file": (fname, b"# Unicode Heading\n\nGreek alpha beta body.\n", "text/markdown")},
    ).status_code in {200, 201}

    encoded = urllib.parse.quote(fname)
    api_get = api_client.get(f"/api/v2/vault/file?path={encoded}")
    assert api_get.status_code == 200, api_get.text
    assert "Greek alpha beta body." in api_get.text

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text(fname).first.click()
    from playwright.sync_api import expect

    expect(page.get_by_text("Greek alpha beta body.").first).to_be_visible()


# ---------------------------------------------------------------------------
# F10 Boundaries: Security Perimeter & Abuse Edge Cases (8 tests)
# ---------------------------------------------------------------------------


def test_t2_f10_01_disallowed_origin_variations_rejected(
    e2e_server: dict[str, Any],
) -> None:
    """T2-F10-01: null, evil subdomain, and lookalike IP Origins are rejected by CORS and CSRF."""
    bad_origins = [
        "null",
        "https://omnidash.evil.com",
        "http://127.0.0.1.evil.com",
    ]
    with httpx.Client(base_url=str(e2e_server["base_url"]), timeout=10.0) as client:
        for origin in bad_origins:
            opt = client.options(
                "/api/v2/deadlines",
                headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
            )
            acao = opt.headers.get("access-control-allow-origin", "")
            assert acao not in {origin, "*"}, f"Disallowed ACAO {acao!r} for origin {origin!r}"

            post = client.post(
                "/api/v2/deadlines",
                headers={"Origin": origin},
                json={"title": "CSRF", "due_date": "2030-01-01T10:00:00+05:30"},
            )
            assert post.status_code == 403, f"Expected 403 for Origin={origin!r}, got {post.status_code}"


def test_t2_f10_02_tailscale_funnel_header_and_spoofed_xff_blocked(
    api_client: httpx.Client,
) -> None:
    """T2-F10-02: Tailscale-Funnel-Request returns 403 even with spoofed X-Forwarded-For: 127.0.0.1."""
    funnel_headers = {
        "Tailscale-Funnel-Request": "1",
        "X-Forwarded-For": "127.0.0.1",
    }
    assert api_client.get("/api/v2/vitals", headers=funnel_headers).status_code == 403
    assert api_client.post(
        "/api/v2/deadlines",
        headers=funnel_headers,
        json={"title": "Funnel", "due_date": "2030-01-01T10:00:00+05:30"},
    ).status_code == 403
    assert api_client.post(
        "/api/v2/timetable/events",
        headers=funnel_headers,
        json={"title": "Funnel", "start_minutes": 60, "end_minutes": 120},
    ).status_code == 403
    assert api_client.post(
        "/api/v2/vault/mkdir",
        headers=funnel_headers,
        json={"path": "FunnelDir"},
    ).status_code == 403


def test_t2_f10_03_missing_origin_referer_rejected_across_all_mutating_methods(
    raw_client: httpx.Client,
) -> None:
    """T2-F10-03: POST, PATCH, PUT, DELETE without Origin/Referer return 403 across all routers."""
    mutations = [
        ("POST", "/api/v2/timetable/events", {"title": "NoOrigin"}),
        ("POST", "/api/v2/projects", {"name": "NoOrigin", "url": "https://example.com"}),
        ("POST", "/api/v2/ritual/toggle", {"item": "math"}),
        ("POST", "/api/v2/vault/mkdir", {"path": "NoOrigin"}),
        ("PATCH", "/api/v2/projects/fake-id", {"name": "X"}),
        ("PUT", "/api/v2/config", {"key": "x"}),
        ("DELETE", "/api/v2/deadlines/fake-id", None),
    ]
    for method, url, payload in mutations:
        resp = raw_client.request(method, url, json=payload)
        assert resp.status_code == 403, (
            f"Expected 403 CSRF block on {method} {url} without Origin/Referer, got {resp.status_code}"
        )


def test_t2_f10_04_production_mode_rejects_default_admin_password(
    tmp_path: Path,
) -> None:
    """T2-F10-04: Production ENV_MODE refuses startup with default or empty OMNIDASH_ADMIN_PASSWORD."""
    repo_root = Path("/home/insan/omnidash")
    for bad_pw in ("dev-insecure-admin-pass", ""):
        env = {
            "PATH": "/usr/bin:/bin",
            "PYTHONPATH": str(repo_root),
            "OMNIDASH_V2_ENV": "production",
            "OMNIDASH_V2_ENV_FILE": "",
            "OMNIDASH_V2_DATA_DIR": str(tmp_path / "v2_data"),
            "OMNIDASH_ADMIN_PASSWORD": bad_pw,
        }
        res = subprocess.run(
            [sys.executable, "-c", "from v2.backend.core.config import get_settings; get_settings()"],
            cwd=str(repo_root),
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert res.returncode != 0, (
            f"Production mode unexpectedly accepted admin password {bad_pw!r}"
        )


def test_t2_f10_05_calendar_ics_missing_and_wrong_token_rejected(
    raw_client: httpx.Client,
    e2e_server: dict[str, Any],
) -> None:
    """T2-F10-05: /calendar.ics rejects missing or wrong token (401/403) and accepts valid token."""
    assert raw_client.get("/calendar.ics").status_code in {401, 403}
    assert raw_client.get("/calendar.ics", params={"token": "wrong-token-xyz"}).status_code in {401, 403}

    valid = raw_client.get("/calendar.ics", params={"token": str(e2e_server["cal_token"])})
    assert valid.status_code == 200, valid.text
    assert "text/calendar" in valid.headers.get("content-type", "")
    assert "BEGIN:VCALENDAR" in valid.text


def test_t2_f10_06_arbitrary_key_injection_and_secret_scrubbing(
    api_client: httpx.Client,
) -> None:
    """T2-F10-06: Extra privileged keys in profile/edit are ignored/rejected and secrets never leak."""
    resp = api_client.post(
        "/api/v2/profile/edit",
        json={
            "display_name": "SecAuditUser",
            "admin_password": "hacked-password",
            "app_password": "hacked-app-password",
            "__proto__": {"polluted": True},
        },
    )
    assert resp.status_code in {200, 400, 422}, resp.text

    for endpoint in ("/api/v2/profile/cp", "/api/v2/config"):
        body = api_client.get(endpoint).text.lower()
        for forbidden in ("admin_password", "app_password", "fernet", "database_url", "hacked-password"):
            assert forbidden not in body, f"Sensitive key {forbidden!r} leaked in {endpoint}"
    assert "hacked-password" not in resp.text.lower()


def test_t2_f10_07_crlf_and_null_byte_filename_injection_rejected(
    api_client: httpx.Client,
) -> None:
    """T2-F10-07: CRLF header injection & null bytes in Vault filenames are rejected (400/422)."""
    for bad_name in ("test\r\nSet-Cookie: pwn=1.txt", "test\x00.txt"):
        up = api_client.post(
            "/api/v2/vault/upload",
            files={"file": (bad_name, b"data", "text/plain")},
        )
        assert up.status_code in {400, 403, 422}, up.text
        assert "set-cookie" not in {k.lower() for k in up.headers.keys()}

        get_r = api_client.get("/api/v2/vault/file", params={"path": bad_name})
        assert get_r.status_code in {400, 403, 404, 422}
        assert "set-cookie" not in {k.lower() for k in get_r.headers.keys()}


def test_t2_f10_08_security_headers_present_on_error_responses(
    api_client: httpx.Client,
) -> None:
    """T2-F10-08: Error responses (404, 422, 403) still include nosniff, SAMEORIGIN, and no tracebacks."""
    error_resps = [
        api_client.get("/api/v2/nonexistent-endpoint-404"),
        api_client.post("/api/v2/deadlines", json={}),
        api_client.get("/api/v2/vitals", headers={"Tailscale-Funnel-Request": "1"}),
    ]
    for resp in error_resps:
        assert resp.status_code in {400, 403, 404, 422}, resp.status_code
        assert resp.headers.get("x-content-type-options", "").lower() == "nosniff"
        assert resp.headers.get("x-frame-options", "").upper() == "SAMEORIGIN"
        assert "Traceback (most recent call last)" not in resp.text
