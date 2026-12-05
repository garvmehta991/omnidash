"""Tier 1 Feature Coverage — F5: Arena Clocks (2/3+1/3 Layout, Laps & Zen Mode) (7 tests)."""

from __future__ import annotations

import datetime
import re
from typing import TYPE_CHECKING, Any

import httpx

from v2.tests.e2e.helpers import assertions, fixtures_data
from v2.tests.e2e.tier1 import now_ist

if TYPE_CHECKING:
    from playwright.sync_api import Page

_CLOCK_LAYOUT_KWARGS: dict[str, str] = {
    "container_sel": ".timer-stage-grid",
    "clock_sel": ".timer-clock-stage",
    "history_sel": ".timer-history-panel",
    "presets_sel": ".timer-presets-row",
    "controls_sel": ".timer-ctrls-row",
    "numerals_sel": ".timer-display-giant, .timer-display, [data-testid='clock-display']",
}


def _extract_sessions(payload: dict[str, Any] | list[Any]) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return payload
    val = payload.get("sessions")
    if isinstance(val, list):
        return val
    return []


def test_t1_f5_01_two_thirds_clock_and_one_third_history_layout(
    page: Page,
) -> None:
    """T1-F5-01: Arena clock renders 2/3 primary clock paired with 1/3 History/Laps panel."""
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto("/arena", wait_until="networkidle")

    assertions.assert_clock_two_thirds_layout(page, **_CLOCK_LAYOUT_KWARGS)
    assertions.assert_no_horizontal_overflow(page)
    page_errors: list[str] = getattr(page, "page_errors", [])
    assert not page_errors, f"Page errors: {page_errors}"


def test_t1_f5_02_presets_above_bold_numerals_controls_below(
    page: Page,
) -> None:
    """T1-F5-02: Presets sit above heavy-bold numerals; Start, Reset, Lap sit below."""
    from playwright.sync_api import expect

    page.goto("/arena", wait_until="networkidle")
    presets = page.locator(".timer-presets-row")
    expect(presets).to_be_visible()
    for text_pat in (r"Stopwatch", r"5m", r"25m", r"45m", r"90m", r"Custom"):
        expect(presets.get_by_role("button", name=re.compile(text_pat, re.I)).first).to_be_visible()

    ctrls = page.locator(".timer-ctrls-row")
    expect(ctrls).to_be_visible()
    for btn_pat in (r"Start", r"Reset", r"Lap"):
        expect(ctrls.get_by_role("button", name=re.compile(btn_pat, re.I)).first).to_be_visible()

    assertions.assert_clock_two_thirds_layout(page, **_CLOCK_LAYOUT_KWARGS)


def test_t1_f5_03_start_pause_lap_and_save_session(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F5-03: Start, record 2 laps, Pause, and Finish & Save persists session with laps."""
    from playwright.sync_api import expect

    page.goto("/arena", wait_until="networkidle")
    ctrls = page.locator(".timer-ctrls-row")
    numerals = page.locator(_CLOCK_LAYOUT_KWARGS["numerals_sel"]).first
    initial_text = numerals.inner_text().strip()

    ctrls.get_by_role("button", name=re.compile(r"^Start$", re.I)).first.click()
    expect(numerals).not_to_have_text(initial_text, timeout=5000)

    lap_btn = ctrls.get_by_role("button", name=re.compile(r"^Lap$", re.I)).first
    lap_btn.click()
    expect(page.locator(".timer-lap-item")).to_have_count(1)
    lap_btn.click()
    expect(page.locator(".timer-lap-item")).to_have_count(2)

    ctrls.get_by_role("button", name=re.compile(r"^Pause$", re.I)).first.click()

    save_btn = page.get_by_role(
        "button", name=re.compile(r"Finish\s*&?\s*Save|Save Session|Complete", re.I)
    ).first
    expect(save_btn).to_be_visible()
    with page.expect_response(
        lambda r: "/api/v2/timer/sessions" in r.url and r.request.method == "POST"
    ) as save_info:
        save_btn.click()
    assert save_info.value.status in (200, 201)

    expect(page.locator(".timer-history-item").first).to_be_visible()
    page.reload(wait_until="networkidle")
    expect(page.locator(".timer-history-item").first).to_be_visible()

    sessions = _extract_sessions(api_client.get("/api/v2/timer/sessions").json())
    assert len(sessions) >= 1


def test_t1_f5_04_history_day_week_month_tab_filtering(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F5-04: History panel Day/Week/Month tabs filter sessions accurately by IST period."""
    from playwright.sync_api import expect

    now = now_ist()
    seeds = [
        ("Today Sprint", now),
        ("Three Days Ago Sprint", now - datetime.timedelta(days=3)),
        ("Fifteen Days Ago Sprint", now - datetime.timedelta(days=15)),
        ("Forty Five Days Ago Sprint", now - datetime.timedelta(days=45)),
    ]
    for label, dt_val in seeds:
        resp = api_client.post(
            "/api/v2/timer/sessions",
            json=fixtures_data.make_timer_session(
                label=label,
                duration_ms=1500000,
                timestamp=int(dt_val.timestamp() * 1000),
            ),
        )
        assert resp.status_code in (200, 201), resp.text

    day_sessions = _extract_sessions(api_client.get("/api/v2/timer/sessions?period=day").json())
    week_sessions = _extract_sessions(api_client.get("/api/v2/timer/sessions?period=week").json())
    month_sessions = _extract_sessions(api_client.get("/api/v2/timer/sessions?period=month").json())

    assert {s["label"] for s in day_sessions} == {"Today Sprint"}
    assert {s["label"] for s in week_sessions} == {"Today Sprint", "Three Days Ago Sprint"}
    assert {s["label"] for s in month_sessions} == {
        "Today Sprint",
        "Three Days Ago Sprint",
        "Fifteen Days Ago Sprint",
    }

    page.goto("/arena", wait_until="networkidle")
    hist = page.locator(".timer-history-panel")

    hist.get_by_role("button", name=re.compile(r"^Day$", re.I)).first.click()
    expect(hist.get_by_text("Today Sprint").first).to_be_visible()
    expect(hist.get_by_text("Three Days Ago Sprint")).to_have_count(0)

    hist.get_by_role("button", name=re.compile(r"^Week$", re.I)).first.click()
    expect(hist.get_by_text("Three Days Ago Sprint").first).to_be_visible()
    expect(hist.get_by_text("Fifteen Days Ago Sprint")).to_have_count(0)

    hist.get_by_role("button", name=re.compile(r"^Month$", re.I)).first.click()
    expect(hist.get_by_text("Fifteen Days Ago Sprint").first).to_be_visible()
    expect(hist.get_by_text("Forty Five Days Ago Sprint")).to_have_count(0)


def test_t1_f5_05_delete_recorded_timer_session(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F5-05: Deleting a timer session from History removes it from UI and Postgres."""
    from playwright.sync_api import expect

    create_resp = api_client.post(
        "/api/v2/timer/sessions",
        json=fixtures_data.make_timer_session(
            label="Delete Me Sprint",
            timestamp=int(now_ist().timestamp() * 1000),
        ),
    )
    assert create_resp.status_code in (200, 201), create_resp.text
    created = create_resp.json().get("session", create_resp.json())
    sid = created["id"]

    page.goto("/arena", wait_until="networkidle")
    item = page.locator(".timer-history-item", has_text="Delete Me Sprint").first
    expect(item).to_be_visible()

    del_btn = item.get_by_role("button", name=re.compile(r"Delete|Remove|×|✕", re.I)).first
    with page.expect_response(
        lambda r: f"/api/v2/timer/sessions/{sid}" in r.url and r.request.method == "DELETE"
    ) as del_info:
        del_btn.click()
    assert del_info.value.status == 200

    expect(page.locator(".timer-history-item", has_text="Delete Me Sprint")).to_have_count(0)
    page.reload(wait_until="networkidle")
    expect(page.locator(".timer-history-item", has_text="Delete Me Sprint")).to_have_count(0)


def test_t1_f5_06_zen_mode_clock_layout_parity(
    page: Page,
) -> None:
    """T1-F5-06: Zen Mode (Z key) sets body.zen-mode-active and keeps 2/3+1/3 clock layout."""
    page.goto("/arena", wait_until="networkidle")
    page.keyboard.press("z")

    assert page.evaluate("document.body.classList.contains('zen-mode-active')") is True
    assertions.assert_clock_two_thirds_layout(page, **_CLOCK_LAYOUT_KWARGS)

    page.keyboard.press("Escape")
    assert page.evaluate("document.body.classList.contains('zen-mode-active')") is False


def test_t1_f5_07_global_top_nav_timer_pill_sync_across_routes(
    page: Page,
) -> None:
    """T1-F5-07: Starting Arena timer syncs live #navGlobalTimer across routes and Pause."""
    from playwright.sync_api import expect

    page.goto("/arena", wait_until="networkidle")
    page.locator(".timer-ctrls-row").get_by_role(
        "button", name=re.compile(r"^Start$", re.I)
    ).first.click()

    nav_timer = page.locator("#navGlobalTimer")
    expect(nav_timer).to_be_visible()
    assert nav_timer.evaluate("el => getComputedStyle(el).display") == "flex"

    page.goto("/", wait_until="networkidle")
    expect(page.locator("#navGlobalTimer")).to_be_visible()

    page.goto("/vault", wait_until="networkidle")
    nav_timer = page.locator("#navGlobalTimer")
    expect(nav_timer).to_be_visible()
    nav_timer.locator(".nav-timer-btn").first.click()

    page.goto("/arena", wait_until="networkidle")
    expect(
        page.locator(".timer-ctrls-row").get_by_role("button", name=re.compile(r"^Start$", re.I)).first
    ).to_be_visible()
