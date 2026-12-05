"""Tier 1 Feature Coverage — F6: Arena Exercises, Class Study & Gamification Unification (8 tests)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import httpx

from v2.tests.e2e.helpers import fixtures_data
from v2.tests.e2e.tier1 import now_ist

if TYPE_CHECKING:
    from playwright.sync_api import Page


def _extract_gamification(payload: dict[str, Any]) -> dict[str, Any]:
    for key in ("gamification", "stats", "data"):
        val = payload.get(key)
        if isinstance(val, dict):
            return val
    return payload


def _extract_ritual(payload: dict[str, Any]) -> dict[str, Any]:
    data = payload.get("data", payload)
    commitments = data.get("commitments")
    if isinstance(commitments, dict):
        return commitments
    return data


def test_t1_f6_01_class_study_timer_updates_ritual_course_and_xp(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F6-01: Completing Class Study timer session awards XP and marks ritual course=true."""
    from playwright.sync_api import expect

    api_client.post("/api/v2/courses", json=fixtures_data.make_course(code="CSC-201"))
    resp = api_client.post(
        "/api/v2/timer/sessions",
        json=fixtures_data.make_class_study_session(
            "CSC-201", timestamp=int(now_ist().timestamp() * 1000)
        ),
    )
    assert resp.status_code in (200, 201), resp.text
    body = resp.json()
    assert body.get("xp_awarded", 0) > 0
    assert body.get("ritual_updated") is True

    ritual = _extract_ritual(api_client.get("/api/v2/ritual").json())
    assert ritual.get("course") is True

    gami = _extract_gamification(api_client.get("/api/v2/arena/gamification").json())
    assert gami.get("xp_total", 0) > 0

    page.goto("/arena", wait_until="networkidle")
    expect(page.locator(".nav-ritual-count")).to_contain_text("1/4")


def test_t1_f6_02_mental_math_drill_updates_mastery_ritual_and_xp(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F6-02: Mental Math completion persists (a,b) mastery, marks ritual math=true, awards XP."""
    from playwright.sync_api import expect

    state_resp = api_client.get("/api/v2/math/mastery")
    assert state_resp.status_code == 200, state_resp.text

    save_resp = api_client.post(
        "/api/v2/math/mastery",
        json={
            "activeMode": "easy",
            "completed_drill": True,
            "modes": {
                "easy": {
                    "mastered": {"7x8": 3, "9x6": 2},
                    "struggled": {"7x9": 1},
                    "lap": 1,
                }
            },
        },
    )
    assert save_resp.status_code == 200, save_resp.text

    ritual = _extract_ritual(api_client.get("/api/v2/ritual").json())
    assert ritual.get("math") is True

    gami = _extract_gamification(api_client.get("/api/v2/arena/gamification").json())
    assert gami.get("xp_total", 0) > 0

    page.goto("/arena", wait_until="networkidle")
    page.locator(".arena-nav-pills").get_by_role("button", name=re.compile(r"Mental Math", re.I)).first.click()
    expect(page.locator("#zetamac-view")).to_be_visible()


def test_t1_f6_03_mental_math_mode_lap_reset(
    api_client: httpx.Client,
) -> None:
    """T1-F6-03: Reset Mode Lap advances lap cleanly without losing historical lap metadata."""
    api_client.post(
        "/api/v2/math/mastery",
        json={
            "activeMode": "easy",
            "modes": {"easy": {"mastered": {"2x3": 1}, "struggled": {}, "lap": 1}},
        },
    )
    reset_resp = api_client.post(
        "/api/v2/math/mastery/reset",
        json={"mode": "easy", "force": True},
    )
    assert reset_resp.status_code == 200, reset_resp.text
    data = reset_resp.json().get("data", {})
    assert data.get("modes", {}).get("easy", {}).get("lap", 0) >= 2


def test_t1_f6_04_typing_arena_snippets_and_stats_persistence(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F6-04: Typing Arena fetches snippets and persists run stats + XP without 422/500."""
    from playwright.sync_api import expect

    snip_resp = api_client.get("/api/v2/typing/snippets")
    assert snip_resp.status_code == 200, snip_resp.text
    snippets = snip_resp.json().get("snippets", [])
    assert len(snippets) >= 1
    first_id = str(snippets[0].get("id", "snip-1"))

    post_resp = api_client.post(
        "/api/v2/typing/stats",
        json={
            "snippet_id": first_id,
            "wpm": 88.5,
            "accuracy": 98.2,
            "time_taken_seconds": 18.4,
            "error_count": 1,
        },
    )
    assert post_resp.status_code == 200, post_resp.text

    stats_resp = api_client.get("/api/v2/typing/stats")
    assert stats_resp.status_code == 200, stats_resp.text
    stats = stats_resp.json().get("stats", stats_resp.json())
    assert stats.get("bestWpm", 0) >= 88.5 or stats.get("wpm", 0) >= 88.5

    page.goto("/arena", wait_until="networkidle")
    page.locator(".arena-nav-pills").get_by_role("button", name=re.compile(r"Typing", re.I)).first.click()
    expect(page.locator("#typing-view")).to_be_visible()
    page_errors: list[str] = getattr(page, "page_errors", [])
    assert not page_errors, f"Page errors: {page_errors}"


def test_t1_f6_05_quant_puzzles_katex_sm2_and_mark_mastered(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F6-05: Quant Puzzles renders KaTeX math and Mark Mastered updates ritual prob=true & XP."""
    from playwright.sync_api import expect

    list_resp = api_client.get("/api/v2/puzzles")
    assert list_resp.status_code == 200, list_resp.text
    puzzles = list_resp.json().get("puzzles", [])
    assert len(puzzles) >= 1
    puzzle_id = str(puzzles[0]["id"])

    page.goto("/arena", wait_until="networkidle")
    page.locator(".arena-nav-pills").get_by_role("button", name=re.compile(r"Puzzles", re.I)).first.click()
    expect(page.locator("#puzzles-view")).to_be_visible()
    expect(page.locator("#puzzles-view .katex").first).to_be_visible()

    master_resp = api_client.post(f"/api/v2/puzzles/{puzzle_id}/master", json={"quality": 5})
    assert master_resp.status_code == 200, master_resp.text

    ritual = _extract_ritual(api_client.get("/api/v2/ritual").json())
    assert ritual.get("prob") is True

    gami = _extract_gamification(api_client.get("/api/v2/arena/gamification").json())
    assert gami.get("xp_total", 0) > 0


def test_t1_f6_06_daily_ritual_toggle_preserves_sibling_commitments(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F6-06: Toggling one ritual item preserves all sibling commitments and updates header."""
    from playwright.sync_api import expect

    r1 = api_client.post("/api/v2/ritual/toggle", json={"item": "math"})
    assert r1.status_code == 200, r1.text
    c1 = _extract_ritual(r1.json())
    assert c1.get("math") is True

    r2 = api_client.post("/api/v2/ritual/toggle", json={"item": "course"})
    assert r2.status_code == 200, r2.text
    c2 = _extract_ritual(r2.json())
    assert c2.get("math") is True, "Toggling 'course' must not reset sibling 'math'!"
    assert c2.get("course") is True
    assert c2.get("prob") is False
    assert c2.get("cp") is False

    page.goto("/", wait_until="networkidle")
    expect(page.locator(".nav-ritual-count")).to_contain_text("2/4")


def test_t1_f6_07_unified_gamification_xp_level_and_streak(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F6-07: Combined Math + Puzzle + Class Study updates unified XP, level, streak & Profile."""
    from playwright.sync_api import expect

    api_client.post("/api/v2/courses", json=fixtures_data.make_course(code="CSC-201"))
    api_client.post(
        "/api/v2/timer/sessions",
        json=fixtures_data.make_class_study_session(
            "CSC-201", timestamp=int(now_ist().timestamp() * 1000)
        ),
    )
    api_client.post(
        "/api/v2/math/mastery",
        json={
            "activeMode": "easy",
            "completed_drill": True,
            "modes": {"easy": {"mastered": {"5x5": 1}, "struggled": {}, "lap": 1}},
        },
    )
    puzzles = api_client.get("/api/v2/puzzles").json().get("puzzles", [])
    if puzzles:
        api_client.post(f"/api/v2/puzzles/{puzzles[0]['id']}/master", json={"quality": 4})

    gami_resp = api_client.get("/api/v2/arena/gamification")
    assert gami_resp.status_code == 200, gami_resp.text
    gami = _extract_gamification(gami_resp.json())

    assert gami["xp_total"] > 0
    assert gami["level"] >= 1
    assert 0 <= gami["xp_current"] < gami["xp_target"]
    assert gami["streak_days"] >= 1
    ledger = gami.get("recent_ledger", [])
    assert len(ledger) >= 1
    if len(ledger) <= 50:
        assert sum(int(entry.get("xp_delta", 0)) for entry in ledger) == gami["xp_total"]

    page.goto("/profile", wait_until="networkidle")
    expect(page.locator(".level-progression-panel")).to_contain_text(str(gami["level"]))


def test_t1_f6_08_live_header_ritual_tray_sync_across_views(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F6-08: Header ritual badge and tray reflect live ritual completion without full reload."""
    from playwright.sync_api import expect

    page.goto("/", wait_until="networkidle")
    badge = page.locator(".nav-ritual-count")
    expect(badge).to_contain_text("0/4")

    page.locator(".od-nav__ritual-btn").click()
    resp = api_client.post("/api/v2/ritual/toggle", json={"item": "cp"})
    assert resp.status_code == 200, resp.text

    expect(badge).to_contain_text("1/4", timeout=5000)
