"""Tier 2 Boundary & Corner-Case Tests: F1 (Timetable, 7) & F2 (War Room, 6).

Opaque-box E2E tests verifying time bounds, exact-touch vs 1-min overlap conflicts,
day-end/cross-midnight handling, validation errors, 3-way sub-column overlaps,
past countdown clamping, malicious course URLs, empty War Room states, overdue
deadline boundaries, DOMPurify HTML/SVG sanitization, and IMAP/capture error bounds.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from v2.tests.e2e.conftest import to_asyncpg_dsn
from v2.tests.e2e.helpers.assertions import (
    assert_no_external_cdn_requests,
    assert_no_horizontal_overflow,
    assert_no_xss,
)
from v2.tests.e2e.helpers.fixtures_data import (
    make_course,
    make_deadline,
    make_inbox_item,
    make_timetable_event,
)

IST = timezone(timedelta(hours=5, minutes=30))


def _current_monday_date() -> datetime:
    now = datetime.now(IST)
    monday = now - timedelta(days=now.weekday())
    return monday.replace(hour=0, minute=0, second=0, microsecond=0)


def _week_day_iso(day_of_week: int, week_offset: int = 0) -> str:
    monday = _current_monday_date() + timedelta(weeks=week_offset)
    return (monday + timedelta(days=day_of_week)).date().isoformat()


def _seed_inbox_item_pg(db_url: str, item: dict[str, Any]) -> None:
    """Seed an inbox_items row directly into isolated omnidash_test via sync psycopg."""
    import json
    import psycopg

    now_iso = datetime.now(IST).isoformat()
    with psycopg.connect(to_asyncpg_dsn(db_url)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO inbox_items (
                    id, msg_id, subject, sender, snippet, guessed_date, course,
                    status, created_at, updated_at, body, category, confidence,
                    html_body, attachments
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s::jsonb
                )
                ON CONFLICT (id) DO NOTHING
                """,
                (
                    item["id"],
                    item["msg_id"],
                    item["subject"],
                    item.get("sender"),
                    item.get("snippet"),
                    item.get("guessed_date"),
                    item.get("course"),
                    item.get("status", "pending"),
                    now_iso,
                    now_iso,
                    item.get("body"),
                    item.get("category", "academic"),
                    item.get("confidence", "high"),
                    item.get("html_body"),
                    json.dumps(item.get("attachments", [])),
                ),
            )
        conn.commit()


# ---------------------------------------------------------------------------
# F1 Boundaries: Timetable Overlaps, Time Bounds & Validation (7 tests)
# ---------------------------------------------------------------------------


def test_t2_f1_01_exact_boundary_touch_no_conflict(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F1-01: Back-to-back touching slots (09:00-10:00 and 10:00-11:00) do not conflict."""
    mon_iso = _week_day_iso(0)
    ev_a = make_timetable_event(
        title="Slot Touch Alpha",
        day_of_week=0,
        event_date=mon_iso,
        start_minutes=540,
        end_minutes=600,
    )
    resp_a = api_client.post("/api/v2/timetable/events", json=ev_a)
    assert resp_a.status_code in {200, 201}, resp_a.text

    check_resp = api_client.post(
        "/api/v2/timetable/check-conflict",
        json={
            "day_of_week": 0,
            "event_date": mon_iso,
            "start_minutes": 600,
            "end_minutes": 660,
        },
    )
    assert check_resp.status_code == 200, check_resp.text
    conflicts = check_resp.json().get("conflicts", [])
    assert conflicts == [], f"Expected zero conflicts for exact touch, got {conflicts}"

    ev_b = make_timetable_event(
        title="Slot Touch Beta",
        day_of_week=0,
        event_date=mon_iso,
        start_minutes=600,
        end_minutes=660,
    )
    resp_b = api_client.post("/api/v2/timetable/events", json=ev_b)
    assert resp_b.status_code in {200, 201}, resp_b.text

    page.goto("/", wait_until="networkidle")
    timetable = page.locator("#section-timetable")
    assert timetable.is_visible()
    alpha_el = timetable.get_by_text("Slot Touch Alpha").first
    beta_el = timetable.get_by_text("Slot Touch Beta").first
    assert alpha_el.is_visible()
    assert beta_el.is_visible()

    box_a = alpha_el.bounding_box()
    box_b = beta_el.bounding_box()
    assert box_a is not None and box_b is not None
    assert box_a["y"] + box_a["height"] <= box_b["y"] + 4.0
    assert not page.page_errors
    assert_no_external_cdn_requests(page.external_requests)


def test_t2_f1_02_one_minute_overlap_triggers_conflict(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F1-02: A 1-minute overlap (09:00-10:01 vs 10:00-11:00) triggers conflict warning."""
    mon_iso = _week_day_iso(0)
    ev_a = make_timetable_event(
        title="Overlap Base Alpha",
        day_of_week=0,
        event_date=mon_iso,
        start_minutes=540,
        end_minutes=601,
    )
    resp_a = api_client.post("/api/v2/timetable/events", json=ev_a)
    assert resp_a.status_code in {200, 201}, resp_a.text

    check_resp = api_client.post(
        "/api/v2/timetable/check-conflict",
        json={
            "day_of_week": 0,
            "event_date": mon_iso,
            "start_minutes": 600,
            "end_minutes": 660,
        },
    )
    assert check_resp.status_code == 200, check_resp.text
    conflicts = check_resp.json().get("conflicts", [])
    assert len(conflicts) >= 1, "Expected 1-minute overlap to report conflict"
    assert any("Overlap Base Alpha" in str(c) for c in conflicts)

    ev_b = make_timetable_event(
        title="Overlap Edge Beta",
        day_of_week=0,
        event_date=mon_iso,
        start_minutes=600,
        end_minutes=660,
    )
    resp_b = api_client.post("/api/v2/timetable/events", json=ev_b)
    assert resp_b.status_code in {200, 201}, resp_b.text

    page.goto("/", wait_until="networkidle")
    timetable = page.locator("#section-timetable")
    assert timetable.is_visible()
    assert timetable.get_by_text("Overlap Base Alpha").first.is_visible()
    assert timetable.get_by_text("Overlap Edge Beta").first.is_visible()

    conflict_markers = timetable.locator(
        "[data-conflict='true'], .timetable-conflict, .conflict-badge, .conflict-warning"
    )
    has_marker = conflict_markers.count() > 0 or (
        "conflict" in timetable.inner_text().lower()
        or "overlap" in timetable.inner_text().lower()
    )
    assert has_marker, "Expected explicit UI conflict indicator on overlapping slots"
    assert_no_horizontal_overflow(page)


def test_t2_f1_03_invalid_time_ranges_rejected_without_mutating_db(
    api_client: httpx.Client,
) -> None:
    """T2-F1-03: Zero-length, inverted, negative, and >1440 minute ranges return 400/422."""
    mon_iso = _week_day_iso(0)
    bad_ranges = [
        (600, 600),
        (660, 600),
        (-10, 60),
        (1380, 1500),
        (1440, 1500),
    ]
    for start_m, end_m in bad_ranges:
        payload = make_timetable_event(
            title=f"Bad Range {start_m}-{end_m}",
            day_of_week=0,
            event_date=mon_iso,
            start_minutes=start_m,
            end_minutes=end_m,
        )
        resp = api_client.post("/api/v2/timetable/events", json=payload)
        assert resp.status_code in {400, 422}, (
            f"Expected 400/422 for range ({start_m}, {end_m}), got {resp.status_code}: {resp.text}"
        )

    valid_resp = api_client.post(
        "/api/v2/timetable/events",
        json=make_timetable_event(
            title="Valid Guarded Slot",
            day_of_week=0,
            event_date=mon_iso,
            start_minutes=540,
            end_minutes=600,
        ),
    )
    assert valid_resp.status_code in {200, 201}, valid_resp.text
    created = valid_resp.json().get("event", valid_resp.json())
    event_id = created["id"]

    patch_bad = api_client.patch(
        f"/api/v2/timetable/events/{event_id}",
        json={"start_minutes": 700, "end_minutes": 650},
    )
    assert patch_bad.status_code in {400, 422}, patch_bad.text

    week_resp = api_client.get(f"/api/v2/timetable?week_start={mon_iso}")
    assert week_resp.status_code == 200
    events = week_resp.json().get("events", week_resp.json())
    matched = [e for e in events if e.get("id") == event_id]
    assert len(matched) == 1
    assert matched[0]["start_minutes"] == 540
    assert matched[0]["end_minutes"] == 600


def test_t2_f1_04_day_end_boundary_and_cross_midnight_handling(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F1-04: Sun 23:30-23:59 succeeds cleanly; cross-midnight >1440 is rejected cleanly."""
    sun_iso = _week_day_iso(6)
    late_valid = make_timetable_event(
        title="Sunday Late Review",
        day_of_week=6,
        event_date=sun_iso,
        start_minutes=1410,
        end_minutes=1439,
    )
    resp_ok = api_client.post("/api/v2/timetable/events", json=late_valid)
    assert resp_ok.status_code in {200, 201}, resp_ok.text

    cross_midnight = make_timetable_event(
        title="Cross Midnight Spill",
        day_of_week=6,
        event_date=sun_iso,
        start_minutes=1410,
        end_minutes=1470,
    )
    resp_bad = api_client.post("/api/v2/timetable/events", json=cross_midnight)
    assert resp_bad.status_code in {400, 422}, resp_bad.text

    page.goto("/", wait_until="networkidle")
    assert page.locator("#section-timetable").get_by_text("Sunday Late Review").first.is_visible()
    assert_no_horizontal_overflow(page)


def test_t2_f1_05_empty_whitespace_and_oversized_title_handling(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F1-05: Empty/whitespace titles return 400/422; 220-char title does not break UI layout."""
    tue_iso = _week_day_iso(1)
    for empty_title in ("", "   \t\n  "):
        resp = api_client.post(
            "/api/v2/timetable/events",
            json=make_timetable_event(title=empty_title, event_date=tue_iso),
        )
        assert resp.status_code in {400, 422}, resp.text

    long_title = "AlgorithmicComplexitySeminar_" + ("X" * 200)
    resp_long = api_client.post(
        "/api/v2/timetable/events",
        json=make_timetable_event(title=long_title, event_date=tue_iso),
    )
    assert resp_long.status_code in {200, 201, 400, 422}, resp_long.text
    if resp_long.status_code in {200, 201}:
        page.goto("/", wait_until="networkidle")
        assert page.locator("#section-timetable").is_visible()
        assert_no_horizontal_overflow(page)


def test_t2_f1_06_invalid_category_day_of_week_and_unknown_event_id(
    api_client: httpx.Client,
) -> None:
    """T2-F1-06: Invalid day_of_week/category return 400/422; unknown event PATCH/DELETE return 404."""
    mon_iso = _week_day_iso(0)
    invalid_payloads: list[dict[str, Any]] = [
        make_timetable_event(day_of_week=-1, event_date=mon_iso),
        make_timetable_event(day_of_week=7, event_date=mon_iso),
        make_timetable_event(day_of_week="Funday", event_date=mon_iso),
        make_timetable_event(category="nonexistent_category_xyz", event_date=mon_iso),
    ]
    for payload in invalid_payloads:
        resp = api_client.post("/api/v2/timetable/events", json=payload)
        assert resp.status_code in {400, 422}, (
            f"Expected 400/422 for invalid payload {payload}, got {resp.status_code}"
        )

    patch_404 = api_client.patch(
        "/api/v2/timetable/events/missing-event-id-999",
        json={"title": "Updated"},
    )
    assert patch_404.status_code == 404, patch_404.text

    del_404 = api_client.delete("/api/v2/timetable/events/missing-event-id-999")
    assert del_404.status_code == 404, del_404.text


def test_t2_f1_07_three_simultaneous_overlapping_events_and_recurring_multiweek(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F1-07: 3 simultaneous slots stay individually clickable & recurring slots span weeks."""
    tue_iso = _week_day_iso(1)
    next_tue_iso = _week_day_iso(1, week_offset=1)
    titles = ["Triple Slot A", "Triple Slot B", "Triple Slot C"]

    for idx, title in enumerate(titles):
        resp = api_client.post(
            "/api/v2/timetable/events",
            json=make_timetable_event(
                title=title,
                day_of_week=1,
                event_date=tue_iso,
                start_minutes=840,
                end_minutes=900,
                is_recurring=(idx == 0),
                category=["lecture", "study", "personal"][idx],
            ),
        )
        assert resp.status_code in {200, 201}, resp.text

    next_week_resp = api_client.get(f"/api/v2/timetable?week_start={_week_day_iso(0, week_offset=1)}")
    assert next_week_resp.status_code == 200, next_week_resp.text
    next_events = next_week_resp.json().get("events", next_week_resp.json())
    assert any(
        ev.get("title") == "Triple Slot A" and (ev.get("is_recurring") or ev.get("event_date") == next_tue_iso)
        for ev in next_events
    ), "Recurring slot missing from next week query"

    page.goto("/", wait_until="networkidle")
    timetable = page.locator("#section-timetable")
    from playwright.sync_api import expect

    boxes = []
    for title in titles:
        loc = timetable.locator(".tt-event-card", has_text=title).first
        expect(loc).to_be_visible()
        box = loc.bounding_box()
        assert box is not None and box["width"] > 10 and box["height"] > 10
        boxes.append(box)

    # All 3 cards must occupy distinct horizontal sub-columns rather than full occlusion
    xs = sorted(round(b["x"], 1) for b in boxes)
    assert xs[0] < xs[1] < xs[2], f"Expected 3 distinct sub-column x positions, got {boxes}"
    assert_no_horizontal_overflow(page)


# ---------------------------------------------------------------------------
# F2 Boundaries: War Room Edge Cases (6 tests)
# ---------------------------------------------------------------------------


def test_t2_f2_01_past_intern_target_date_clamps_to_zero_never_negative(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F2-01: Past intern_target_date displays 00/TARGET REACHED without negative digits."""
    past_date = (datetime.now(IST) - timedelta(days=14)).date().isoformat()
    cfg_resp = api_client.post(
        "/api/v2/config",
        json={"intern_target_date": past_date},
    )
    assert cfg_resp.status_code in {200, 201}, cfg_resp.text

    page.goto("/", wait_until="networkidle")
    card = page.locator("#warRoomCountdownCard")
    assert card.is_visible()
    text = card.inner_text()
    assert not any(tok.startswith("-") for tok in text.split()), (
        f"Countdown should never render negative values: {text!r}"
    )
    digits = [d.inner_text().strip() for d in card.locator(".digit-num").all()]
    assert digits, "Expected countdown .digit-num elements"
    assert all(not d.startswith("-") and d.isdigit() for d in digits), (
        f"Expected non-negative digits, got {digits}"
    )
    assert all(int(d) == 0 for d in digits) or "REACHED" in text.upper()


def test_t2_f2_02_malicious_course_url_schemes_rejected(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F2-02: Course links reject javascript:, ftp:, file:, and data: URL schemes."""
    unsafe_urls = [
        "javascript:alert(1)",
        "ftp://bad.example.com/notes",
        "file:///etc/passwd",
        "data:text/html,<script>window.__xss=1</script>",
    ]
    for bad_url in unsafe_urls:
        resp = api_client.post(
            "/api/v2/courses",
            json=make_course(code="SEC-999", url=bad_url),
        )
        assert resp.status_code in {400, 422}, (
            f"Expected 400/422 for unsafe course URL {bad_url!r}, got {resp.status_code}"
        )

    ok_resp = api_client.post(
        "/api/v2/courses",
        json=make_course(code="CSC-201", url="https://iitr.ac.in/csc201"),
    )
    assert ok_resp.status_code in {200, 201}, ok_resp.text

    page.goto("/", wait_until="networkidle")
    bad_hrefs = page.evaluate(
        """() => Array.from(document.querySelectorAll('a[href]'))
            .map(a => a.getAttribute('href') || '')
            .filter(h => /^(javascript|data|vbscript|file):/i.test(h.trim()))"""
    )
    assert bad_hrefs == [], f"Found unsafe link hrefs in DOM: {bad_hrefs}"
    assert_no_xss(page)


def test_t2_f2_03_empty_inbox_contests_deadlines_clean_empty_states(
    e2e_server: dict[str, Any],
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F2-03: Empty Inbox, Contests, and Deadlines render clean terminal states with 0 errors."""
    runtime_dir = e2e_server["data_dir"] / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    (runtime_dir / "contests_cache.json").write_text('{"contests": []}', encoding="utf-8")

    assert api_client.get("/api/v2/inbox").status_code == 200
    assert api_client.get("/api/v2/deadlines").status_code == 200
    assert api_client.get("/api/v2/contests").status_code == 200

    page.goto("/", wait_until="networkidle")
    for sel in ("#section-inbox", "#section-deadlines", "#section-contests"):
        sec = page.locator(sel)
        assert sec.is_visible(), f"Missing War Room section {sel}"
        body_text = sec.inner_text()
        assert "undefined" not in body_text.lower()
        assert "nan" not in body_text.lower().split()

    assert not page.page_errors, f"Unexpected page errors: {page.page_errors}"


def test_t2_f2_04_overdue_deadline_one_minute_boundary(
    api_client: httpx.Client,
    page: Any,
) -> None:
    """T2-F2-04: Past-due deadline shows OVERDUE badge; near-future deadline shows active countdown."""
    now = datetime.now(IST)
    past_due = (now - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%S+05:30")
    future_due = (now + timedelta(minutes=20)).strftime("%Y-%m-%dT%H:%M:%S+05:30")

    r1 = api_client.post(
        "/api/v2/deadlines",
        json=make_deadline(title="Overdue Quiz Boundary", due_date=past_due),
    )
    r2 = api_client.post(
        "/api/v2/deadlines",
        json=make_deadline(title="Active Quiz Boundary", due_date=future_due),
    )
    assert r1.status_code in {200, 201}, r1.text
    assert r2.status_code in {200, 201}, r2.text

    page.goto("/", wait_until="networkidle")
    deadlines_sec = page.locator("#section-deadlines")
    past_row = deadlines_sec.locator(".deadline-item", has_text="Overdue Quiz Boundary").first
    future_row = deadlines_sec.locator(".deadline-item", has_text="Active Quiz Boundary").first
    assert past_row.is_visible()
    assert future_row.is_visible()

    assert "OVERDUE" in past_row.inner_text().upper()
    assert "OVERDUE" not in future_row.inner_text().upper()


def test_t2_f2_05_inbox_html_preview_sanitizes_style_svg_and_js_links(
    e2e_db_url: str,
    page: Any,
) -> None:
    """T2-F2-05: Inbox HTML preview strips <style>, <svg onload>, and javascript: links."""
    item = make_inbox_item(
        id="inbox-t2-xss-01",
        msg_id="<t2-xss-01@iitr.ac.in>",
        subject="Sanitization Check Notice",
        snippet="Safe Exam Notice inside email",
        body="Safe Exam Notice inside email",
        html_body=(
            "<style>body{display:none !important;}</style>"
            '<svg xmlns="http://www.w3.org/2000/svg" onload="window.__xss3=3"></svg>'
            '<img src=x onerror="window.__xss=1">'
            '<a href="javascript:window.__xss4=4">Malicious Link</a>'
            "<p><b>Safe Exam Notice</b> inside email</p>"
        ),
    )
    _seed_inbox_item_pg(e2e_db_url, item)

    page.goto("/", wait_until="networkidle")
    inbox = page.locator("#section-inbox")
    row = inbox.get_by_text("Sanitization Check Notice").first
    assert row.is_visible()
    row.click()

    modal = page.locator(".modal-backdrop, [role='dialog']").first
    assert modal.is_visible()
    assert "Safe Exam Notice" in modal.inner_text()
    assert page.locator("body").is_visible()

    unsafe_dom = page.evaluate(
        """() => ({
            onloadCount: document.querySelectorAll('[onload], [onerror]').length,
            jsLinks: Array.from(document.querySelectorAll('a[href]'))
                .filter(a => (a.getAttribute('href') || '').toLowerCase().startsWith('javascript:')).length,
        })"""
    )
    assert unsafe_dom["onloadCount"] == 0, unsafe_dom
    assert unsafe_dom["jsLinks"] == 0, unsafe_dom
    assert_no_xss(page)


def test_t2_f2_06_malformed_imap_config_and_capture_bounds_no_500(
    api_client: httpx.Client,
) -> None:
    """T2-F2-06: Invalid IMAP config/sync returns structured error (no 500/secret echo); capture rejects empty."""
    secret_pw = "super-secret-imap-pass-16"
    bad_imap = api_client.post(
        "/api/v2/inbox/config",
        json={
            "email": "test@invalid.example",
            "app_password": secret_pw,
            "host": "127.0.0.1",
            "port": 1,
        },
    )
    assert bad_imap.status_code != 500, bad_imap.text
    assert secret_pw not in bad_imap.text

    sync_resp = api_client.post("/api/v2/inbox/sync")
    assert sync_resp.status_code in {200, 400, 422, 502}, sync_resp.text
    assert secret_pw not in sync_resp.text

    cfg_get = api_client.get("/api/v2/inbox/config")
    assert cfg_get.status_code in {200, 404}
    assert secret_pw not in cfg_get.text

    empty_cap = api_client.post("/api/v2/capture", json={"content": "   "})
    assert empty_cap.status_code in {400, 422}, empty_cap.text

    huge_cap = api_client.post("/api/v2/capture", json={"content": "N" * 25000})
    assert huge_cap.status_code in {200, 201, 400, 413, 422}, huge_cap.text
