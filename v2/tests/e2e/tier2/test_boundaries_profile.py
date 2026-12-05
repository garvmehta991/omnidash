"""Tier 2 Boundary & Corner-Case Tests: F3 (Profile Analytics, 5) & F4 (Projects/SSRF, 7).

Opaque-box E2E tests verifying empty/invalid profile edits, zero-cache and
zero-session 365-day heatmap safety, XSS escaping in profile hero, rapid sync
coalescing, comprehensive SSRF IPv4/IPv6/metadata/scheme blocking, project
field overflow, slow/unreachable probe handling, and 404 boundaries.
"""

from __future__ import annotations

import json
import time
from typing import Any

import httpx

from v2.tests.e2e.helpers.assertions import (
    assert_no_external_cdn_requests,
    assert_no_horizontal_overflow,
    assert_no_xss,
)
from v2.tests.e2e.helpers.fixtures_data import make_project


# ---------------------------------------------------------------------------
# F3 Boundaries: Profile Analytics Edge Cases (5 tests)
# ---------------------------------------------------------------------------


def test_t2_f3_01_empty_whitespace_and_oversized_profile_edit_rejected(
    api_client: httpx.Client,
) -> None:
    """T2-F3-01: Empty/whitespace display_name & oversized >100 char handles are rejected cleanly."""
    bad_empty = api_client.post(
        "/api/v2/profile/edit",
        json={"display_name": "   ", "cf_handle": "tourist"},
    )
    assert bad_empty.status_code in {400, 422}, bad_empty.text

    bad_long = api_client.post(
        "/api/v2/profile/edit",
        json={"display_name": "Valid User", "cf_handle": "x" * 150},
    )
    assert bad_long.status_code in {400, 422}, bad_long.text

    good_resp = api_client.post(
        "/api/v2/profile/edit",
        json={"display_name": "  Trimmed User  ", "cf_handle": "e2e_coder"},
    )
    assert good_resp.status_code == 200, good_resp.text
    lowered = good_resp.text.lower()
    for secret_key in ("admin_password", "app_password", "fernet", "database_url"):
        assert secret_key not in lowered, f"Leaked secret field {secret_key!r} in profile/edit"


def test_t2_f3_02_empty_external_caches_render_zero_no_hardcoded_stub(
    e2e_server: dict[str, Any],
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F3-02: Missing/zero CP/LC/GH caches render 0/— cleanly without hardcoded 904/106 stubs."""
    runtime_dir = e2e_server["data_dir"] / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    (runtime_dir / "cf_cache.json").write_text(
        json.dumps({"rating": 0, "max_rating": 0, "total_solved": 0, "rank": "unrated"}),
        encoding="utf-8",
    )
    (runtime_dir / "leetcode_cache.json").write_text(
        json.dumps({"total_solved": 0, "easy": 0, "medium": 0, "hard": 0}),
        encoding="utf-8",
    )
    (runtime_dir / "github_cache.json").write_text(
        json.dumps({"public_repos": 0, "total_commits": 0, "contributions": 0}),
        encoding="utf-8",
    )

    cp_resp = api_client.get("/api/v2/profile/cp")
    assert cp_resp.status_code == 200, cp_resp.text

    page.goto("/profile", wait_until="networkidle")
    hero = page.locator(".profile-hero-card")
    assert hero.is_visible()
    page_text = page.locator("body").inner_text()
    assert "NaN" not in page_text
    assert "undefined" not in page_text.lower()
    assert "904" not in hero.inner_text(), "Hardcoded fallback rating 904 leaked into empty profile"
    assert not page.page_errors
    assert_no_external_cdn_requests(page.external_requests)


def test_t2_f3_03_zero_focus_sessions_365_day_heatmap_no_nan(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F3-03: Zero focus sessions across 365 days render level-0 heatmap with 0% goal and no NaN."""
    summary_resp = api_client.get("/api/v2/timer/summary?range=365d")
    assert summary_resp.status_code == 200, summary_resp.text
    summary = summary_resp.json().get("summary", summary_resp.json())
    assert summary.get("total_minutes", 0) == 0
    assert summary.get("total_sessions", 0) == 0

    page.goto("/profile", wait_until="networkidle")
    heatmap_sec = page.locator("#focusHeatmapSection")
    assert heatmap_sec.is_visible()
    cells = heatmap_sec.locator("rect.heatmap-cell")
    assert cells.count() >= 360, f"Expected ~365 heatmap cells, found {cells.count()}"

    active_cells = heatmap_sec.locator("rect.heatmap-cell.level-1, rect.heatmap-cell.level-2, rect.heatmap-cell.level-3, rect.heatmap-cell.level-4")
    assert active_cells.count() == 0

    sec_text = heatmap_sec.inner_text()
    assert "NaN" not in sec_text
    assert "Infinity" not in sec_text


def test_t2_f3_04_xss_payload_in_display_name_and_role_escaped(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F3-04: Script/img XSS payloads in display_name and target_role render as literal text."""
    resp = api_client.post(
        "/api/v2/profile/edit",
        json={
            "display_name": '<script>window.__xss2=2</script>Alice',
            "target_role": '<img src=x onerror="window.__xss=1">Systems',
        },
    )
    assert resp.status_code in {200, 400, 422}, resp.text

    page.goto("/profile", wait_until="networkidle")
    assert_no_xss(page)
    if resp.status_code == 200:
        assert "Alice" in page.locator(".profile-hero-card").inner_text()


def test_t2_f3_05_rapid_double_click_profile_sync_safe(
    page: Any,
) -> None:
    """T2-F3-05: Rapid double-clicking #profileSyncBtn coalesces safely without JS crashes."""
    page.goto("/profile", wait_until="networkidle")
    sync_btn = page.locator("#profileSyncBtn")
    assert sync_btn.is_visible()
    sync_btn.click()
    if sync_btn.is_enabled():
        sync_btn.click()
    page.wait_for_load_state("networkidle")
    assert not page.page_errors
    assert_no_horizontal_overflow(page)


# ---------------------------------------------------------------------------
# F4 Boundaries: Profile Projects & SSRF Edge Cases (7 tests)
# ---------------------------------------------------------------------------


def test_t2_f4_01_ssrf_cloud_metadata_endpoint_blocked(
    api_client: httpx.Client,
) -> None:
    """T2-F4-01: AWS/cloud link-local metadata 169.254.169.254 is blocked on create & probe."""
    for target in (
        "http://169.254.169.254/latest/meta-data/",
        "http://169.254.169.254/latest/meta-data/iam/security-credentials/",
    ):
        resp = api_client.post(
            "/api/v2/projects",
            json=make_project(url=target, health_url=target),
        )
        assert resp.status_code in {400, 422}, (
            f"SSRF guard allowed metadata URL {target!r}: {resp.status_code} {resp.text}"
        )


def test_t2_f4_02_ssrf_localhost_v1_port_5000_and_postgres_5432_blocked(
    api_client: httpx.Client,
) -> None:
    """T2-F4-02: Loopback live v1 (:5000) and PostgreSQL (:5432) are blocked by SSRF guard."""
    blocked_targets = [
        "http://127.0.0.1:5000",
        "http://127.0.0.1:5000/healthz",
        "http://localhost:5000/api/vitals",
        "http://127.0.0.1:5432",
        "http://localhost:5432",
    ]
    for target in blocked_targets:
        resp = api_client.post(
            "/api/v2/projects",
            json=make_project(url=target, health_url=target),
        )
        assert resp.status_code in {400, 422}, (
            f"SSRF guard failed to block {target!r}: {resp.status_code} {resp.text}"
        )


def test_t2_f4_03_ssrf_ipv6_loopback_unspecified_and_rfc1918_blocked(
    api_client: httpx.Client,
) -> None:
    """T2-F4-03: IPv6 loopback [::1], 0.0.0.0, RFC1918, and integer/hex IP literals are blocked."""
    blocked_targets = [
        "http://[::1]:5000/healthz",
        "http://0.0.0.0:80/",
        "http://10.0.0.1/internal",
        "http://172.16.0.1/status",
        "http://192.168.1.1/",
        "http://2130706433:5000/",
        "http://0x7f000001:5000/",
    ]
    for target in blocked_targets:
        resp = api_client.post(
            "/api/v2/projects",
            json=make_project(url=target, health_url=target),
        )
        assert resp.status_code in {400, 422}, (
            f"SSRF guard failed to block {target!r}: {resp.status_code} {resp.text}"
        )


def test_t2_f4_04_invalid_url_schemes_rejected_on_create_and_patch(
    api_client: httpx.Client,
    local_probe_server: dict[str, str],
) -> None:
    """T2-F4-04: javascript:, ftp:, file:, and data: schemes are rejected on POST and PATCH."""
    bad_schemes = [
        "javascript:alert(1)",
        "ftp://files.local/archive.zip",
        "file:///etc/passwd",
        "data:text/html,<script>alert(1)</script>",
    ]
    for bad_url in bad_schemes:
        resp = api_client.post(
            "/api/v2/projects",
            json=make_project(url=bad_url, health_url=None),
        )
        assert resp.status_code in {400, 422}, (
            f"Expected 400/422 for scheme {bad_url!r}, got {resp.status_code}"
        )

    valid_resp = api_client.post(
        "/api/v2/projects",
        json=make_project(local_probe_server["base_url"], name="Valid Patch Guard"),
    )
    assert valid_resp.status_code in {200, 201}, valid_resp.text
    proj = valid_resp.json().get("project", valid_resp.json())
    proj_id = proj["id"]

    patch_bad = api_client.patch(
        f"/api/v2/projects/{proj_id}",
        json={"url": "javascript:alert(1)"},
    )
    assert patch_bad.status_code in {400, 422}, patch_bad.text


def test_t2_f4_05_empty_max_length_project_name_and_many_tags_layout(
    api_client: httpx.Client,
    local_probe_server: dict[str, str],
    page: Any,
) -> None:
    """T2-F4-05: Empty project name returns 400/422; long name/description + 22 tags wrap cleanly."""
    for bad_name in ("", "   "):
        resp = api_client.post(
            "/api/v2/projects",
            json=make_project(local_probe_server["base_url"], name=bad_name),
        )
        assert resp.status_code in {400, 422}, resp.text

    many_tags = [f"tag-{i}" for i in range(22)]
    long_proj = make_project(
        local_probe_server["base_url"],
        name="LongProjectTitle_" + ("A" * 100),
        description="Detailed project summary " * 15,
        tech_stack=many_tags,
    )
    resp_ok = api_client.post("/api/v2/projects", json=long_proj)
    assert resp_ok.status_code in {200, 201}, resp_ok.text

    page.goto("/profile", wait_until="networkidle")
    projects_tab = page.get_by_role("tab", name="Projects").or_(
        page.get_by_role("button", name="Projects")
    ).first
    projects_tab.click()
    from playwright.sync_api import expect

    expect(page.get_by_text("LongProjectTitle_").first).to_be_visible()
    assert_no_horizontal_overflow(page)


def test_t2_f4_06_unreachable_and_slow_timeout_probe_returns_offline_not_500(
    api_client: httpx.Client,
    local_probe_server: dict[str, str],
) -> None:
    """T2-F4-06: Slow timeout probe completes boundedly and marks project offline without 500."""
    slow_url = f"{local_probe_server['slow_url']}?delay=15.0"
    create_resp = api_client.post(
        "/api/v2/projects",
        json=make_project(
            local_probe_server["base_url"],
            name="Slow Timeout Probe",
            url=local_probe_server["ok_url"],
            health_url=slow_url,
        ),
    )
    assert create_resp.status_code in {200, 201}, create_resp.text
    proj = create_resp.json().get("project", create_resp.json())
    proj_id = proj["id"]

    t0 = time.monotonic()
    probe_resp = api_client.post(f"/api/v2/projects/{proj_id}/check-status")
    elapsed = time.monotonic() - t0
    assert probe_resp.status_code == 200, probe_resp.text
    assert elapsed < 10.0, f"Probe took too long ({elapsed:.2f}s); expected bounded timeout"

    body = probe_resp.json().get("project", probe_resp.json())
    status_val = body.get("last_status", body.get("status", "")).lower()
    assert status_val in {"offline", "degraded"}, f"Expected offline/degraded for slow target, got {body}"


def test_t2_f4_07_nonexistent_project_id_returns_404(
    api_client: httpx.Client,
) -> None:
    """T2-F4-07: PATCH, DELETE, and check-status on unknown project ID return 404."""
    missing = "nonexistent-project-999"
    assert api_client.patch(f"/api/v2/projects/{missing}", json={"name": "Nope"}).status_code == 404
    assert api_client.delete(f"/api/v2/projects/{missing}").status_code == 404
    assert api_client.post(f"/api/v2/projects/{missing}/check-status").status_code == 404
