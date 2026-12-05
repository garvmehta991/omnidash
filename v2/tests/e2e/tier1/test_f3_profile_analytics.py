"""Tier 1 Feature Coverage — F3: Profile Dual Pages — Analytics Tab (6 tests)."""

from __future__ import annotations

import datetime
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx

from v2.tests.e2e.helpers import fixtures_data
from v2.tests.e2e.tier1 import now_ist

if TYPE_CHECKING:
    from playwright.sync_api import Page


def test_t1_f3_01_navigate_to_profile_and_verify_analytics_default_tab(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F3-01: Top-nav Profile link opens /profile with Analytics default tab and hero strip."""
    from playwright.sync_api import expect

    cp_resp = api_client.get("/api/v2/profile/cp")
    assert cp_resp.status_code == 200, cp_resp.text

    page.goto("/", wait_until="networkidle")
    page.locator("button.od-nav__link--profile").or_(
        page.get_by_role("button", name=re.compile(r"profile", re.I))
    ).first.click()
    page.wait_for_url(re.compile(r"/profile"))

    tabs = page.locator(".od-tabs")
    expect(tabs).to_be_visible()
    expect(tabs.get_by_text(re.compile(r"Analytics", re.I)).first).to_be_visible()
    expect(tabs.get_by_text(re.compile(r"Projects", re.I)).first).to_be_visible()

    hero = page.locator(".profile-hero-card")
    expect(hero).to_be_visible()
    expect(hero.locator(".hero-fullname")).to_be_visible()
    expect(hero.locator(".cf-rank-pill")).to_be_visible()
    expect(page.locator(".level-progression-panel")).to_be_visible()
    page_errors: list[str] = getattr(page, "page_errors", [])
    assert not page_errors, f"Page errors: {page_errors}"


def test_t1_f3_02_edit_profile_handles_and_metadata_modal(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F3-02: Edit Profile modal persists display fields & handles without leaking secrets."""
    from playwright.sync_api import expect

    page.goto("/profile", wait_until="networkidle")
    edit_btn = page.locator(".avatar-pencil-btn").or_(
        page.get_by_role("button", name=re.compile(r"Edit Profile", re.I))
    ).first
    expect(edit_btn).to_be_visible()
    edit_btn.click()

    page.locator("#modalDisplayName").fill("Aarav Verma")
    page.locator("#modalBatch").fill("26CS1")
    page.locator("#modalTargetRole").fill("Systems Engineer")
    page.locator("#modalCfHandle").fill("e2e_cf_user")
    page.locator("#modalGhHandle").fill("e2e-gh-user")

    with page.expect_response(
        lambda r: "/api/v2/profile/edit" in r.url and r.request.method == "POST"
    ) as resp_info:
        page.locator("#modalSaveBtn").click()
    assert resp_info.value.status == 200
    body_text = resp_info.value.text()
    for secret_key in ("admin_password", "admin_password_hash", "app_password", "fernet_key"):
        assert secret_key not in body_text, f"Secret key {secret_key!r} leaked in /profile/edit"

    expect(page.locator(".hero-fullname")).to_contain_text("Aarav Verma")
    page.reload(wait_until="networkidle")
    expect(page.locator(".hero-fullname")).to_contain_text("Aarav Verma")
    expect(page.locator(".profile-hero-card")).to_contain_text("26CS1")
    expect(page.locator(".platforms-hub-section")).to_contain_text("e2e_cf_user")


def test_t1_f3_03_telemetry_cards_reflect_backend_cache(
    page: Page,
    e2e_server: dict[str, Any],
) -> None:
    """T1-F3-03: Analytics cards render exact seeded CF/LC/GH telemetry rather than stubs."""
    from playwright.sync_api import expect

    runtime_dir = Path(e2e_server["data_dir"]) / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    now_ts = int(now_ist().timestamp())

    cf_cache = {
        "handle": "e2e_cf_user",
        "rating": 1842,
        "maxRating": 1910,
        "rank": "candidate master",
        "maxRank": "candidate master",
        "total_solved": 314,
        "solved_count": 314,
        "streak": 19,
        "rating_distribution": {"1200": 45, "1400": 82, "1600": 110, "1800": 77},
        "topic_distribution": {"dp": 95, "graphs": 64, "number theory": 41},
        "recent_submissions": [],
        "daily_activity": {},
        "updated_at": now_ts,
    }
    lc_cache = {
        "handle": "e2e-lc",
        "total_solved": 427,
        "easy_solved": 140,
        "medium_solved": 215,
        "hard_solved": 72,
        "ranking": 18500,
        "updated_at": now_ts,
    }
    gh_cache = {
        "handle": "e2e-gh",
        "public_repos": 39,
        "followers": 88,
        "contributions": 712,
        "total_contributions": 712,
        "stars": 124,
        "updated_at": now_ts,
    }
    (runtime_dir / "cf_cache.json").write_text(json.dumps(cf_cache), encoding="utf-8")
    (runtime_dir / "leetcode_cache.json").write_text(json.dumps(lc_cache), encoding="utf-8")
    (runtime_dir / "github_cache.json").write_text(json.dumps(gh_cache), encoding="utf-8")

    page.goto("/profile", wait_until="networkidle")
    expect(page.locator(".profile-hero-card")).to_contain_text("1842")
    expect(page.locator(".cf-rating-card")).to_be_visible()
    expect(page.locator(".leetcode-telemetry-card")).to_contain_text("427")
    gh_card = page.locator(".github-telemetry-card")
    expect(gh_card).to_be_visible()
    assert "39" in gh_card.inner_text() or "712" in gh_card.inner_text()


def test_t1_f3_04_focus_analytics_heatmap_and_metrics(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F3-04: 365-day Focus Analytics heatmap and 2x2 metrics reflect seeded timer sessions."""
    from playwright.sync_api import expect

    today_ist = now_ist()
    yesterday_ist = today_ist - datetime.timedelta(days=1)

    for label, dt_val, dur_ms in (
        ("Today Focus Block", today_ist, 2700000),
        ("Yesterday Focus Block", yesterday_ist, 1800000),
    ):
        payload = fixtures_data.make_timer_session(
            label=label,
            duration_ms=dur_ms,
            timestamp=int(dt_val.timestamp() * 1000),
        )
        resp = api_client.post("/api/v2/timer/sessions", json=payload)
        assert resp.status_code in (200, 201), resp.text

    page.goto("/profile", wait_until="networkidle")
    heatmap_sec = page.locator("#focusHeatmapSection")
    expect(heatmap_sec).to_be_visible()

    today_iso = today_ist.date().isoformat()
    today_cell = heatmap_sec.locator(f'rect.heatmap-cell[data-date="{today_iso}"]').first
    expect(today_cell).to_be_visible()
    cls_attr = today_cell.get_attribute("class") or ""
    assert any(f"level-{lvl}" in cls_attr for lvl in (1, 2, 3, 4)), (
        f"Expected active heatmap level-1..4 for {today_iso}, got {cls_attr!r}"
    )

    sessions_stat = page.locator("#focusTotalSessions")
    expect(sessions_stat).to_be_visible()
    assert int(re.sub(r"\D", "", sessions_stat.inner_text()) or "0") >= 2


def test_t1_f3_05_manual_profile_sync_button(
    page: Page,
) -> None:
    """T1-F3-05: Profile Sync button invokes POST /api/v2/profile/sync and recovers cleanly."""
    from playwright.sync_api import expect

    page.goto("/profile", wait_until="networkidle")
    sync_btn = page.locator("#profileSyncBtn")
    expect(sync_btn).to_be_visible()

    with page.expect_response(
        lambda r: "/api/v2/profile/sync" in r.url and r.request.method == "POST"
    ) as sync_info:
        sync_btn.click()
    assert sync_info.value.status == 200
    expect(sync_btn).to_be_enabled()
    page_errors: list[str] = getattr(page, "page_errors", [])
    assert not page_errors, f"Page errors: {page_errors}"


def test_t1_f3_06_verified_coding_platforms_links(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F3-06: Verified Coding Profiles section renders 7 platform links with safe rel attributes."""
    from playwright.sync_api import expect

    edit_resp = api_client.post(
        "/api/v2/profile/edit",
        json={
            "cf_handle": "tourist",
            "leetcode_handle": "e2e_lc",
            "github_handle": "e2e_gh",
            "codechef_handle": "e2e_cc",
            "atcoder_handle": "e2e_ac",
            "hackerrank_handle": "e2e_hr",
            "handles": {"kaggle": "e2e_kg"},
        },
    )
    assert edit_resp.status_code == 200, edit_resp.text

    page.goto("/profile", wait_until="networkidle")
    hub = page.locator(".platforms-hub-section")
    expect(hub).to_be_visible()

    links = hub.locator('a[href^="http"]')
    assert links.count() >= 7, f"Expected >= 7 platform links, found {links.count()}"
    for idx in range(links.count()):
        anchor = links.nth(idx)
        assert anchor.get_attribute("target") == "_blank"
        rel_tokens = set((anchor.get_attribute("rel") or "").lower().split())
        assert {"noopener", "noreferrer"} <= rel_tokens
