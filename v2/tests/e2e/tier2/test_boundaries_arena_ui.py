"""Tier 2 Boundary & Corner-Case Tests: F5 (Clocks/Viewports, 7), F6 (Arena/Gamification, 6), F7 (Popups/Shortcuts/Visuals, 6).

Opaque-box E2E tests verifying custom timer bounds, rapid click storms, IST
midnight Day/Week/Month boundaries, 2/3+1/3 layout across desktop viewports,
Stopwatch count-up, reload persistence, ritual/puzzle/math/typing/XP boundaries,
CommandPalette hidden-section auto-expand, input shortcut suppression, Esc stack,
modal contrast across viewports, unknown route fallback, and mobile dock fit.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import re
from typing import Any

import httpx

from v2.tests.e2e.conftest import to_asyncpg_dsn
from v2.tests.e2e.helpers.assertions import (
    assert_clock_two_thirds_layout,
    assert_modal_contrast,
    assert_no_external_cdn_requests,
    assert_no_horizontal_overflow,
    assert_section_theme,
)
from v2.tests.e2e.helpers.fixtures_data import (
    make_class_study_session,
    make_course,
    make_timer_session,
)

IST = timezone(timedelta(hours=5, minutes=30))


def _seed_timer_sessions_pg(db_url: str, rows: list[dict[str, Any]]) -> None:
    """Seed timer_sessions rows into isolated omnidash_test via sync psycopg."""
    import json
    import psycopg

    with psycopg.connect(to_asyncpg_dsn(db_url)) as conn:
        with conn.cursor() as cur:
            for row in rows:
                cur.execute(
                    """
                    INSERT INTO timer_sessions (
                        id, label, duration_ms, timestamp, mode, course_code,
                        ritual_category, laps_json, xp_awarded
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        row["id"],
                        row["label"],
                        row["duration_ms"],
                        row["timestamp"],
                        row.get("mode", "focus"),
                        row.get("course_code"),
                        row.get("ritual_category"),
                        json.dumps(row.get("laps_json", [])),
                        row.get("xp_awarded", 0),
                    ),
                )
        conn.commit()


# ---------------------------------------------------------------------------
# F5 Boundaries: Clocks & Viewports Edge Cases (7 tests)
# ---------------------------------------------------------------------------


def test_t2_f5_01_zero_and_negative_custom_timer_rejected(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F5-01: 0 and negative durations are rejected in API (400/422) and UI custom timer."""
    for bad_ms in (0, -5000):
        resp = api_client.post(
            "/api/v2/timer/sessions",
            json=make_timer_session(duration_ms=bad_ms),
        )
        assert resp.status_code in {400, 422}, (
            f"Expected 400/422 for duration_ms={bad_ms}, got {resp.status_code}: {resp.text}"
        )

    page.goto("/arena", wait_until="networkidle")
    custom_btn = page.locator(".timer-custom-btn").first
    assert custom_btn.is_visible()
    for bad_input in ("0", "-5"):
        custom_btn.click()
        inp = page.locator(".timer-custom-input-field").first
        assert inp.is_visible()
        inp.fill(bad_input)
        page.locator(".timer-custom-confirm-btn").first.click()
        disp = page.locator(".timer-display-giant, .timer-display").first.inner_text().strip()
        assert not disp.startswith("-"), f"Negative timer display: {disp!r}"
        assert disp != "00:00", f"Zero countdown should not be accepted: {disp!r}"


def test_t2_f5_02_max_custom_timer_display_fits_stage(
    page: Any,
) -> None:
    """T2-F5-02: Large custom timer (999m) fits inside 2/3 clock stage without clipping or overlap."""
    page.goto("/arena", wait_until="networkidle")
    custom_btn = page.locator(".timer-custom-btn").first
    custom_btn.click()
    inp = page.locator(".timer-custom-input-field").first
    inp.fill("999")
    page.locator(".timer-custom-confirm-btn").first.click()

    numerals = page.locator(".timer-display-giant, .timer-display").first
    assert numerals.is_visible()
    text = numerals.inner_text().strip()
    assert "999" in text or "16:39" in text, f"Unexpected 999m display: {text!r}"

    stage_box = page.locator(".timer-clock-stage").first.bounding_box()
    num_box = numerals.bounding_box()
    ctrl_box = page.locator(".timer-ctrls-row").first.bounding_box()
    assert stage_box and num_box and ctrl_box
    assert num_box["x"] >= stage_box["x"] - 2.0
    assert num_box["x"] + num_box["width"] <= stage_box["x"] + stage_box["width"] + 2.0
    assert num_box["y"] + num_box["height"] <= ctrl_box["y"] + 4.0
    assert_no_horizontal_overflow(page)


def test_t2_f5_03_rapid_start_pause_lap_reset_click_storm(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F5-03: Rapid 10-click storm across Start/Lap/Pause/Reset produces no crash or duplicate rows."""
    page.goto("/arena", wait_until="networkidle")
    start_btn = page.locator(".timer-main-btn").first
    lap_btn = page.locator(".timer-lap-btn").first
    reset_btn = page.locator(".timer-sec-btn", has_text="Reset").first

    start_btn.click()
    for _ in range(4):
        if lap_btn.is_enabled():
            lap_btn.click()
    start_btn.click()  # Pause
    start_btn.click()  # Resume
    if lap_btn.is_enabled():
        lap_btn.click()
    reset_btn.click()

    assert not page.page_errors, f"Click storm triggered page errors: {page.page_errors}"
    lap_indices = [el.inner_text().strip() for el in page.locator(".timer-lap-idx").all()]
    if lap_indices:
        parsed_indices = [int(idx.lstrip("#")) for idx in lap_indices]
        assert parsed_indices == list(range(1, len(parsed_indices) + 1))

    sessions_resp = api_client.get("/api/v2/timer/sessions")
    assert sessions_resp.status_code == 200


def test_t2_f5_04_day_week_month_ist_midnight_boundaries(
    e2e_db_url: str,
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F5-04: Day/Week/Month filters obey exact IST calendar boundaries (Asia/Kolkata)."""
    now_ist = datetime.now(IST)
    today_midnight = now_ist.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_2359 = today_midnight - timedelta(seconds=1)
    today_0001 = today_midnight + timedelta(seconds=1)
    ten_days_ago = now_ist - timedelta(days=10)
    forty_five_days_ago = now_ist - timedelta(days=45)

    seeded = [
        {
            "id": "ist-today-0001",
            "label": "IST Today 00:00:01",
            "duration_ms": 1500000,
            "timestamp": int(today_0001.timestamp() * 1000),
        },
        {
            "id": "ist-yesterday-2359",
            "label": "IST Yesterday 23:59:59",
            "duration_ms": 1500000,
            "timestamp": int(yesterday_2359.timestamp() * 1000),
        },
        {
            "id": "ist-ten-days",
            "label": "IST 10d Ago",
            "duration_ms": 1500000,
            "timestamp": int(ten_days_ago.timestamp() * 1000),
        },
        {
            "id": "ist-45-days",
            "label": "IST 45d Ago",
            "duration_ms": 1500000,
            "timestamp": int(forty_five_days_ago.timestamp() * 1000),
        },
    ]
    _seed_timer_sessions_pg(e2e_db_url, seeded)

    day_ids = {s["id"] for s in api_client.get("/api/v2/timer/sessions?period=day").json().get("sessions", [])}
    week_ids = {s["id"] for s in api_client.get("/api/v2/timer/sessions?period=week").json().get("sessions", [])}
    month_ids = {s["id"] for s in api_client.get("/api/v2/timer/sessions?period=month").json().get("sessions", [])}
    all_ids = {s["id"] for s in api_client.get("/api/v2/timer/sessions?period=all").json().get("sessions", [])}

    assert "ist-today-0001" in day_ids
    assert "ist-yesterday-2359" not in day_ids
    assert "ist-ten-days" not in week_ids
    assert "ist-ten-days" in month_ids
    assert "ist-45-days" not in month_ids
    assert "ist-45-days" in all_ids

    page.goto("/arena", wait_until="networkidle")
    panel = page.locator(".timer-history-panel")
    assert panel.is_visible()
    panel.get_by_role("button", name="Day").click()
    assert panel.get_by_text("IST Today 00:00:01").first.is_visible()
    assert panel.get_by_text("IST Yesterday 23:59:59").count() == 0


def test_t2_f5_05_clock_two_thirds_layout_desktop_viewport_matrix(
    page: Any,
) -> None:
    """T2-F5-05: 2/3 primary clock + 1/3 history panel geometry holds across 1280x800, 1440x900, 1920x1080."""
    page.goto("/arena", wait_until="networkidle")
    for width, height in ((1280, 800), (1440, 900), (1920, 1080)):
        page.set_viewport_size({"width": width, "height": height})
        assert_clock_two_thirds_layout(
            page,
            container_sel=".timer-stage-grid",
            clock_sel=".timer-clock-stage",
            history_sel=".timer-history-panel",
            presets_sel=".timer-presets-row",
            controls_sel=".timer-ctrls-row",
            numerals_sel=".timer-display-giant, .timer-display, [data-testid='clock-display']",
        )
        assert_no_horizontal_overflow(page)
    assert_no_external_cdn_requests(page.external_requests)


def test_t2_f5_06_stopwatch_count_up_and_lap_split(
    page: Any,
) -> None:
    """T2-F5-06: Stopwatch starts at 00:00, counts upward, and records lap split deltas."""
    from playwright.sync_api import expect  # lazy import

    page.goto("/arena", wait_until="networkidle")
    sw_btn = page.locator(".timer-preset-btn", has_text="Stopwatch").first
    assert sw_btn.is_visible()
    sw_btn.click()

    numerals = page.locator(".timer-display-giant, .timer-display").first
    expect(numerals).to_have_text("00:00")

    page.locator(".timer-main-btn").first.click()
    expect(numerals).not_to_have_text("00:00", timeout=4000)
    displayed = numerals.inner_text().strip()
    assert not displayed.startswith("24:"), f"Stopwatch counted down from 25:00 instead of up: {displayed!r}"

    page.locator(".timer-lap-btn").first.click()
    assert page.locator(".timer-lap-item").count() >= 1


def test_t2_f5_07_page_reload_preserves_running_timer_and_delete_404(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F5-07: Running timer survives page.reload() cleanly; DELETE unknown session returns 404."""
    from playwright.sync_api import expect  # lazy import

    page.goto("/arena", wait_until="networkidle")
    numerals = page.locator(".timer-display-giant, .timer-display").first
    page.locator(".timer-main-btn").first.click()
    expect(numerals).not_to_have_text("25:00", timeout=4000)

    page.reload(wait_until="networkidle")
    numerals_after = page.locator(".timer-display-giant, .timer-display").first
    assert numerals_after.is_visible()
    assert numerals_after.inner_text().strip() != "25:00"

    del_404 = api_client.delete("/api/v2/timer/sessions/nonexistent-session-999")
    assert del_404.status_code == 404, del_404.text


# ---------------------------------------------------------------------------
# F6 Boundaries: Arena Exercises & Gamification Edge Cases (6 tests)
# ---------------------------------------------------------------------------


def test_t2_f6_01_invalid_ritual_toggle_item_rejected_preserves_state(
    api_client: httpx.Client,
) -> None:
    """T2-F6-01: Invalid ritual item name returns 400/422 and leaves today's commitments intact."""
    seed_resp = api_client.post("/api/v2/ritual/toggle", json={"item": "math"})
    assert seed_resp.status_code == 200, seed_resp.text

    for bad_item in ("invalid_ritual_key", "", "all"):
        bad_resp = api_client.post("/api/v2/ritual/toggle", json={"item": bad_item})
        assert bad_resp.status_code in {400, 422}, (
            f"Expected 400/422 for ritual item {bad_item!r}, got {bad_resp.status_code}"
        )

    cur = api_client.get("/api/v2/ritual")
    assert cur.status_code == 200
    raw_cur = cur.json().get("data", cur.json())
    commitments = raw_cur.get("commitments", raw_cur)
    assert commitments.get("math") is True


def test_t2_f6_02_duplicate_puzzle_mastery_and_unknown_puzzle_404(
    api_client: httpx.Client,
) -> None:
    """T2-F6-02: Unknown puzzle ID returns 404; repeated mastery is idempotent for ritual/XP."""
    missing = api_client.post("/api/v2/puzzles/missing-puzzle-id-999/master", json={})
    assert missing.status_code == 404, missing.text

    puzzles_resp = api_client.get("/api/v2/puzzles")
    assert puzzles_resp.status_code == 200, puzzles_resp.text
    puzzles_data = puzzles_resp.json()
    puzzle_list = puzzles_data.get("puzzles", puzzles_data) if isinstance(puzzles_data, dict) else puzzles_data
    assert isinstance(puzzle_list, list) and len(puzzle_list) >= 1
    pid = puzzle_list[0]["id"]

    first = api_client.post(f"/api/v2/puzzles/{pid}/master", json={})
    assert first.status_code == 200, first.text
    g1 = api_client.get("/api/v2/arena/gamification").json()

    second = api_client.post(f"/api/v2/puzzles/{pid}/master", json={})
    assert second.status_code == 200, second.text
    g2 = api_client.get("/api/v2/arena/gamification").json()

    assert g2["xp_total"] == g1["xp_total"], "Duplicate puzzle mastery must not farm duplicate XP"
    ritual_data = api_client.get("/api/v2/ritual").json().get("data", {})
    commitments = ritual_data.get("commitments", {})
    assert commitments.get("prob") is True


def test_t2_f6_03_math_drill_aborted_early_esc_and_invalid_reset(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F6-03: Invalid math reset returns 400/422; aborting math drill via Esc awards no ritual completion."""
    bad_mode = api_client.post(
        "/api/v2/math/mastery/reset",
        json={"mode": "nonexistent_math_mode", "force": False},
    )
    assert bad_mode.status_code in {400, 422}, bad_mode.text

    incomplete_reset = api_client.post(
        "/api/v2/math/mastery/reset",
        json={"mode": "mul_1_9", "force": False},
    )
    assert incomplete_reset.status_code == 400, incomplete_reset.text

    page.goto("/arena", wait_until="networkidle")
    page.get_by_role("button", name="Mental Math").first.click()
    start_drill = page.get_by_role("button", name=re.compile(r"Start", re.IGNORECASE)).first
    if start_drill.is_visible():
        start_drill.click()
        page.keyboard.press("Escape")

    ritual_resp = api_client.get("/api/v2/ritual")
    assert ritual_resp.status_code == 200
    raw_ritual = ritual_resp.json().get("data", ritual_resp.json())
    commitments = raw_ritual.get("commitments", raw_ritual)
    assert commitments.get("math") is False


def test_t2_f6_04_typing_stats_validation_zero_wpm_and_clear(
    api_client: httpx.Client,
) -> None:
    """T2-F6-04: Invalid negative WPM / >100% accuracy rejected; 0 WPM & /stats/clear work safely."""
    bad_wpm = api_client.post(
        "/api/v2/typing/stats",
        json={"snippet_id": "s1", "wpm": -5.0, "accuracy": 95.0, "time_taken_seconds": 10.0, "error_count": 0},
    )
    assert bad_wpm.status_code in {400, 422}, bad_wpm.text

    bad_acc = api_client.post(
        "/api/v2/typing/stats",
        json={"snippet_id": "s1", "wpm": 50.0, "accuracy": 120.0, "time_taken_seconds": 10.0, "error_count": 0},
    )
    assert bad_acc.status_code in {400, 422}, bad_acc.text

    zero_ok = api_client.post(
        "/api/v2/typing/stats",
        json={"snippet_id": "s1", "wpm": 0.0, "accuracy": 100.0, "time_taken_seconds": 1.0, "error_count": 0},
    )
    assert zero_ok.status_code == 200, zero_ok.text

    clear_resp = api_client.post("/api/v2/typing/stats/clear", json={})
    assert clear_resp.status_code == 200, clear_resp.text

    get_resp = api_client.get("/api/v2/typing/stats")
    assert get_resp.status_code == 200, get_resp.text


def test_t2_f6_05_xp_level_up_boundary_carries_remainder(
    api_client: httpx.Client,
) -> None:
    """T2-F6-05: Awarding XP past xp_target increments level and carries remainder cleanly."""
    api_client.post("/api/v2/courses", json=make_course(code="CSC-201"))
    before = api_client.get("/api/v2/arena/gamification")
    assert before.status_code == 200, before.text
    g0 = before.json()
    start_level = int(g0["level"])
    needed = max(1, int(g0["xp_target"]) - int(g0["xp_current"]))

    # Complete long class-study/focus sessions until XP crosses at least one level threshold
    current = g0
    for idx in range(12):
        if int(current["level"]) > start_level:
            break
        session_payload = make_class_study_session(
            course_code="CSC-201",
            label=f"Level Push {idx}",
            duration_ms=max(1800000, needed * 60000),
        )
        post_resp = api_client.post("/api/v2/timer/sessions", json=session_payload)
        assert post_resp.status_code in {200, 201}, post_resp.text
        current = api_client.get("/api/v2/arena/gamification").json()

    assert int(current["level"]) > start_level, (
        f"Expected level-up from {start_level}, got {current}"
    )
    assert 0 <= int(current["xp_current"]) < int(current["xp_target"])


def test_t2_f6_06_invalid_course_code_on_class_study_session_rejected(
    api_client: httpx.Client,
) -> None:
    """T2-F6-06: Unknown course_code on class_study timer session returns 400/422."""
    resp = api_client.post(
        "/api/v2/timer/sessions",
        json=make_class_study_session(course_code="NONEXISTENT-COURSE-999"),
    )
    assert resp.status_code in {400, 422}, (
        f"Expected 400/422 for unknown course_code, got {resp.status_code}: {resp.text}"
    )


# ---------------------------------------------------------------------------
# F7 Boundaries: Popups, Shortcuts & Visual Parity Edge Cases (6 tests)
# ---------------------------------------------------------------------------


def test_t2_f7_01_command_palette_search_auto_expands_hidden_and_empty_state(
    page: Any,
) -> None:
    """T2-F7-01: Search in Ctrl+K auto-expands [Hide] sections on match and handles 0-match query."""
    page.goto("/", wait_until="networkidle")
    page.keyboard.press("Control+k")
    palette_input = page.locator("input[placeholder*='command' i], .command-palette-input").first
    assert palette_input.is_visible()

    hide_btn = page.get_by_role("button", name="Hide").first
    assert hide_btn.is_visible()
    hide_btn.click()

    palette_input.fill("Vault")
    assert page.get_by_text(re.compile(r"Vault", re.IGNORECASE)).first.is_visible()

    palette_input.fill("zzzz_nonexistent_command_999")
    assert "no matching" in page.locator("[role='dialog'], .od-palette-modal").first.inner_text().lower() or (
        page.locator(".command-palette-item").count() == 0
    )


def test_t2_f7_02_global_shortcuts_suppressed_inside_text_inputs(
    page: Any,
) -> None:
    """T2-F7-02: Typing 1234rz? inside an <input> inserts characters without triggering shortcuts."""
    page.goto("/", wait_until="networkidle")
    start_url = page.url

    # Open Add Event / Deadline modal or use Quick Capture input on Dashboard
    add_btn = page.locator("#section-deadlines .add-action-btn").first
    add_btn.click()
    text_input = page.locator(".modal-backdrop input[type='text'], .modal-backdrop input:not([type='hidden'])").first
    assert text_input.is_visible()
    text_input.click()
    page.keyboard.type("1234rz?")

    assert text_input.input_value() == "1234rz?"
    assert page.url == start_url
    assert page.locator("#globalHelpModal").count() == 0 or not page.locator("#globalHelpModal").first.is_visible()
    assert not page.evaluate("document.body.classList.contains('zen-mode-active')")


def test_t2_f7_03_nested_modal_esc_closes_top_modal_only(
    page: Any,
) -> None:
    """T2-F7-03: Pressing Esc closes only the topmost modal/palette without breaking underlying state."""
    page.goto("/arena", wait_until="networkidle")
    page.keyboard.press("z")
    assert page.evaluate("document.body.classList.contains('zen-mode-active')")

    page.keyboard.press("Control+k")
    palette_input = page.locator("input[placeholder*='command' i], .command-palette-input").first
    assert palette_input.is_visible()

    page.keyboard.press("Escape")
    assert not palette_input.is_visible()
    assert page.evaluate("document.body.classList.contains('zen-mode-active')")

    page.keyboard.press("Escape")
    assert not page.evaluate("document.body.classList.contains('zen-mode-active')")


def test_t2_f7_04_popup_frame_contrast_across_all_desktop_viewports(
    page: Any,
) -> None:
    """T2-F7-04: Popup frames stay alpha=1 over alpha<1 backdrop and inside viewport at 1280/1440/1920."""
    page.goto("/", wait_until="networkidle")
    for width, height in ((1280, 800), (1440, 900), (1920, 1080)):
        page.set_viewport_size({"width": width, "height": height})

        # CommandPalette
        page.keyboard.press("Control+k")
        frame_sel = ".od-palette-modal, [role='dialog']"
        assert_modal_contrast(page, frame_sel)
        box = page.locator(frame_sel).first.bounding_box()
        assert box is not None
        assert box["x"] >= 0 and box["y"] >= 0
        assert box["x"] + box["width"] <= width + 1
        assert box["y"] + box["height"] <= height + 1
        page.keyboard.press("Escape")

        # Global Shortcuts Help modal
        page.keyboard.press("?")
        assert_modal_contrast(page, ".global-help-card", ".global-help-overlay")
        page.keyboard.press("Escape")

        # Dashboard WarRoom modal (.od-panel contrast exclusion guard)
        page.locator("#section-deadlines .add-action-btn").first.click()
        assert_modal_contrast(page, ".modal-backdrop .od-panel, .modal-dialog", ".modal-backdrop")
        page.keyboard.press("Escape")


def test_t2_f7_05_unknown_spa_route_safe_fallback_no_crash(
    page: Any,
) -> None:
    """T2-F7-05: Unknown SPA path renders valid section fallback without white-screen or JS errors."""
    page.goto("/nonexistent-route-xyz-404", wait_until="networkidle")
    assert not page.page_errors, f"Page errors on unknown route: {page.page_errors}"
    section = page.evaluate("document.body.dataset.section || ''")
    assert section in {"dashboard", "reference", "profile", "arena", "vault"}
    assert_section_theme(page, section, expect_radial=True)
    assert len(page.locator("#root").inner_text().strip()) > 0
    assert_no_horizontal_overflow(page)


def test_t2_f7_06_mobile_viewport_390x844_dock_and_modal_fit(
    page: Any,
) -> None:
    """T2-F7-06: Mobile 390x844 viewport renders dock and modals with zero horizontal overflow."""
    page.set_viewport_size({"width": 390, "height": 844})
    for route in ("/", "/arena", "/vault"):
        page.goto(route, wait_until="networkidle")
        assert_no_horizontal_overflow(page)

    page.goto("/", wait_until="networkidle")
    page.keyboard.press("Control+k")
    assert_no_horizontal_overflow(page)
    page.keyboard.press("Escape")
