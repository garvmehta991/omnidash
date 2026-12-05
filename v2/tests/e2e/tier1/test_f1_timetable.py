"""Tier 1 Feature Coverage — F1: Dashboard 7-Day Interactive Weekly Timetable (8 tests)."""

from __future__ import annotations

import datetime
import re
from typing import TYPE_CHECKING, Any

import httpx

from v2.tests.e2e.helpers import assertions, fixtures_data
from v2.tests.e2e.tier1 import current_week_monday_ist, day_iso_in_current_week

if TYPE_CHECKING:
    from playwright.sync_api import Page


def _extract_events(payload: dict[str, Any] | list[Any]) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return payload
    for key in ("events", "items", "timetable_events", "data"):
        val = payload.get(key)
        if isinstance(val, list):
            return val
    return []


def _extract_event(payload: dict[str, Any]) -> dict[str, Any]:
    val = payload.get("event")
    if isinstance(val, dict):
        return val
    return payload


def _seed_timetable_event(api_client: httpx.Client, **overrides: Any) -> dict[str, Any]:
    day_of_week = int(overrides.get("day_of_week", 1))
    defaults: dict[str, Any] = {
        "event_date": day_iso_in_current_week(day_of_week),
    }
    defaults.update(overrides)
    payload = fixtures_data.make_timetable_event(**defaults)
    resp = api_client.post("/api/v2/timetable/events", json=payload)
    assert resp.status_code in (200, 201), f"Failed to seed event: {resp.status_code} {resp.text}"
    return _extract_event(resp.json())


def test_t1_f1_01_render_seven_day_timetable_grid(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F1-01: Render 7-day Google Calendar-style timetable grid inside Dashboard."""
    from playwright.sync_api import expect

    monday_iso = current_week_monday_ist().isoformat()
    api_resp = api_client.get(f"/api/v2/timetable?week_start={monday_iso}")
    assert api_resp.status_code == 200, api_resp.text

    page.goto("/", wait_until="networkidle")
    section = page.locator("#section-timetable")
    expect(section).to_be_visible()

    left_col = page.locator(".dashboard-col-left")
    if left_col.count() > 0:
        assert left_col.locator("#section-timetable").count() > 0

    for day_abbr in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"):
        day_loc = section.get_by_text(re.compile(rf"\b{day_abbr}\b", re.IGNORECASE)).first
        expect(day_loc).to_be_visible()

    hour_marker = section.get_by_text(re.compile(r"\b(0?7:00|0?8:00|0?9:00|7\s*AM|8\s*AM)\b", re.I)).first
    expect(hour_marker).to_be_visible()

    assertions.assert_no_horizontal_overflow(page)
    page_errors: list[str] = getattr(page, "page_errors", [])
    assert not page_errors, f"Page errors: {page_errors}"


def test_t1_f1_02_create_timetable_event_via_slot_click_and_modal(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F1-02: Create timetable event via slot click/modal and verify Postgres persistence."""
    from playwright.sync_api import expect

    page.goto("/", wait_until="networkidle")
    section = page.locator("#section-timetable")
    expect(section).to_be_visible()

    # Click Tuesday 14:00 slot or Add button inside timetable section
    slot_target = section.locator(
        '[data-day="1"][data-hour="14"], [data-day="1"][data-minutes="840"], '
        '[data-day="Tue"][data-hour="14"], [data-slot="1-840"]'
    ).first
    if slot_target.count() > 0 and slot_target.is_visible():
        slot_target.click()
    else:
        add_btn = section.get_by_role("button", name=re.compile(r"\+?\s*(Add|New|Create)", re.I)).first
        add_btn.click()

    title_input = page.get_by_label(re.compile(r"Title", re.I)).or_(
        page.get_by_placeholder(re.compile(r"title|event", re.I))
    ).first
    expect(title_input).to_be_visible()
    title_input.fill("Algorithms Lecture")

    category_select = page.get_by_label(re.compile(r"Category", re.I)).first
    if category_select.count() > 0 and category_select.is_visible():
        category_select.select_option("lecture")

    day_select = page.get_by_label(re.compile(r"Day", re.I)).first
    if day_select.count() > 0 and day_select.is_visible():
        try:
            day_select.select_option("1")
        except Exception:  # noqa: BLE001
            day_select.select_option(label="Tuesday")

    start_input = page.get_by_label(re.compile(r"Start", re.I)).first
    if start_input.count() > 0 and start_input.is_visible():
        start_input.fill("14:00")

    end_input = page.get_by_label(re.compile(r"End", re.I)).first
    if end_input.count() > 0 and end_input.is_visible():
        end_input.fill("15:30")

    save_btn = page.get_by_role("button", name=re.compile(r"Save|Create|Add Event", re.I)).first
    with page.expect_response(
        lambda r: "/api/v2/timetable/events" in r.url and r.request.method == "POST"
    ) as resp_info:
        save_btn.click()
    assert resp_info.value.status in (200, 201)

    event_card = section.locator(".tt-event-card", has_text="Algorithms Lecture").first
    expect(event_card).to_be_visible()
    card_box = event_card.bounding_box()
    assert card_box is not None and card_box["height"] > 20.0

    page.reload(wait_until="networkidle")
    expect(page.locator("#section-timetable").get_by_text("Algorithms Lecture").first).to_be_visible()

    monday_iso = current_week_monday_ist().isoformat()
    list_resp = api_client.get(f"/api/v2/timetable?week_start={monday_iso}")
    assert list_resp.status_code == 200
    events = _extract_events(list_resp.json())
    assert any(ev.get("title") == "Algorithms Lecture" for ev in events)


def test_t1_f1_03_edit_existing_timetable_event(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F1-03: Edit existing timetable event title, category, and end time."""
    from playwright.sync_api import expect

    created = _seed_timetable_event(
        api_client,
        title="Algorithms Lecture",
        category="lecture",
        day_of_week=1,
        start_minutes=840,
        end_minutes=930,
    )
    event_id = created["id"]

    page.goto("/", wait_until="networkidle")
    section = page.locator("#section-timetable")
    card = section.get_by_text("Algorithms Lecture").first
    expect(card).to_be_visible()
    initial_box = card.bounding_box()
    assert initial_box is not None

    card.click()
    title_input = page.get_by_label(re.compile(r"Title", re.I)).or_(
        page.get_by_placeholder(re.compile(r"title|event", re.I))
    ).first
    expect(title_input).to_be_visible()
    title_input.fill("DSA Lab")

    category_select = page.get_by_label(re.compile(r"Category", re.I)).first
    if category_select.count() > 0 and category_select.is_visible():
        category_select.select_option("study")

    end_input = page.get_by_label(re.compile(r"End", re.I)).first
    if end_input.count() > 0 and end_input.is_visible():
        end_input.fill("16:00")

    save_btn = page.get_by_role("button", name=re.compile(r"Save|Update", re.I)).first
    with page.expect_response(
        lambda r: f"/api/v2/timetable/events/{event_id}" in r.url
        and r.request.method in ("PATCH", "PUT")
    ) as resp_info:
        save_btn.click()
    assert resp_info.value.status == 200

    updated_card = section.get_by_text("DSA Lab").first
    expect(updated_card).to_be_visible()

    page.reload(wait_until="networkidle")
    expect(page.locator("#section-timetable").get_by_text("DSA Lab").first).to_be_visible()
    assert page.locator("#section-timetable").get_by_text("Algorithms Lecture").count() == 0

    monday_iso = current_week_monday_ist().isoformat()
    events = _extract_events(api_client.get(f"/api/v2/timetable?week_start={monday_iso}").json())
    matched = [ev for ev in events if ev.get("id") == event_id]
    assert matched and matched[0]["title"] == "DSA Lab"
    assert matched[0]["category"] == "study"
    assert matched[0]["end_minutes"] == 960


def test_t1_f1_04_delete_timetable_event(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F1-04: Delete timetable event via UI and verify removal across reload."""
    from playwright.sync_api import expect

    created = _seed_timetable_event(
        api_client,
        title="Transient Seminar",
        day_of_week=2,
        start_minutes=600,
        end_minutes=660,
    )
    event_id = created["id"]

    page.goto("/", wait_until="networkidle")
    section = page.locator("#section-timetable")
    card = section.get_by_text("Transient Seminar").first
    expect(card).to_be_visible()
    card.click()

    del_btn = page.get_by_role("button", name=re.compile(r"Delete|Remove", re.I)).first
    expect(del_btn).to_be_visible()
    with page.expect_response(
        lambda r: f"/api/v2/timetable/events/{event_id}" in r.url
        and r.request.method == "DELETE"
    ) as resp_info:
        del_btn.click()
        confirm_btn = page.get_by_role("button", name=re.compile(r"Confirm|Yes|Delete", re.I))
        if confirm_btn.count() > 1:
            confirm_btn.last.click()
    assert resp_info.value.status == 200

    expect(section.get_by_text("Transient Seminar")).to_have_count(0)
    page.reload(wait_until="networkidle")
    expect(page.locator("#section-timetable").get_by_text("Transient Seminar")).to_have_count(0)


def test_t1_f1_05_drag_and_drop_reschedule_across_days_and_times(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F1-05: Pointer drag-and-drop reschedules event from Tue 14:00 to Thu 10:00."""
    from playwright.sync_api import expect

    created = _seed_timetable_event(
        api_client,
        title="Moveable Lecture",
        day_of_week=1,
        start_minutes=840,
        end_minutes=900,
    )
    event_id = created["id"]

    page.goto("/", wait_until="networkidle")
    section = page.locator("#section-timetable")
    card = section.get_by_text("Moveable Lecture").first
    expect(card).to_be_visible()

    target_cell = section.locator(
        '[data-day="3"][data-hour="10"], [data-day="3"][data-minutes="600"], '
        '[data-day="Thu"][data-hour="10"], [data-slot="3-600"]'
    ).first
    expect(target_cell).to_be_visible()

    src_box = card.bounding_box()
    dst_box = target_cell.bounding_box()
    assert src_box and dst_box

    with page.expect_response(
        lambda r: f"/api/v2/timetable/events/{event_id}" in r.url
        and r.request.method in ("PATCH", "PUT")
    ) as resp_info:
        page.mouse.move(src_box["x"] + src_box["width"] / 2, src_box["y"] + src_box["height"] / 2)
        page.mouse.down()
        page.mouse.move(
            dst_box["x"] + dst_box["width"] / 2,
            dst_box["y"] + dst_box["height"] / 2,
            steps=12,
        )
        page.mouse.up()
    assert resp_info.value.status == 200

    page.reload(wait_until="networkidle")
    monday_iso = current_week_monday_ist().isoformat()
    events = _extract_events(api_client.get(f"/api/v2/timetable?week_start={monday_iso}").json())
    moved = [ev for ev in events if ev.get("id") == event_id]
    assert moved
    assert moved[0]["day_of_week"] == 3
    assert moved[0]["start_minutes"] == 600
    assert moved[0]["end_minutes"] == 660


def test_t1_f1_06_resize_event_duration_via_bottom_handle(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F1-06: Drag bottom resize handle extends event duration and persists."""
    from playwright.sync_api import expect

    created = _seed_timetable_event(
        api_client,
        title="Resizable Block",
        day_of_week=3,
        start_minutes=600,
        end_minutes=660,
    )
    event_id = created["id"]

    page.goto("/", wait_until="networkidle")
    section = page.locator("#section-timetable")
    card = section.get_by_text("Resizable Block").first
    expect(card).to_be_visible()

    event_container = section.locator(f'[data-event-id="{event_id}"]').first
    if event_container.count() == 0:
        event_container = card.locator("xpath=ancestor::*[@draggable or contains(@class,'event')][1]")
    initial_box = event_container.bounding_box() or card.bounding_box()
    assert initial_box is not None

    resize_handle = event_container.locator(
        '.resize-handle, [data-resize-handle], [class*="resize"]'
    ).first
    if resize_handle.count() > 0 and resize_handle.is_visible():
        h_box = resize_handle.bounding_box()
        assert h_box is not None
        start_x = h_box["x"] + h_box["width"] / 2
        start_y = h_box["y"] + h_box["height"] / 2
    else:
        start_x = initial_box["x"] + initial_box["width"] / 2
        start_y = initial_box["y"] + initial_box["height"] - 3.0

    # Drag down by one 60-minute height increment (at least initial card height)
    delta_y = max(40.0, initial_box["height"])
    with page.expect_response(
        lambda r: f"/api/v2/timetable/events/{event_id}" in r.url
        and r.request.method in ("PATCH", "PUT")
    ) as resp_info:
        page.mouse.move(start_x, start_y)
        page.mouse.down()
        page.mouse.move(start_x, start_y + delta_y, steps=10)
        page.mouse.up()
    assert resp_info.value.status == 200

    page.reload(wait_until="networkidle")
    monday_iso = current_week_monday_ist().isoformat()
    events = _extract_events(api_client.get(f"/api/v2/timetable?week_start={monday_iso}").json())
    resized = [ev for ev in events if ev.get("id") == event_id]
    assert resized and resized[0]["end_minutes"] > 660


def test_t1_f1_07_recurring_weekly_slot_and_next_week_display(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F1-07: Recurring weekly slot appears in both current week and next week."""
    from playwright.sync_api import expect

    _seed_timetable_event(
        api_client,
        title="CP Practice",
        category="contest",
        day_of_week=5,
        event_date=day_iso_in_current_week(5),
        start_minutes=1080,
        end_minutes=1200,
        is_recurring=True,
        recurrence_rule="WEEKLY",
    )

    page.goto("/", wait_until="networkidle")
    section = page.locator("#section-timetable")
    expect(section.get_by_text("CP Practice").first).to_be_visible()

    next_monday = (current_week_monday_ist() + datetime.timedelta(weeks=1)).isoformat()
    next_btn = section.get_by_role("button", name=re.compile(r"next|>|›", re.I)).first
    with page.expect_response(
        lambda r: "/api/v2/timetable" in r.url and next_monday in r.url
    ) as resp_info:
        next_btn.click()
    assert resp_info.value.status == 200

    next_events = _extract_events(resp_info.value.json())
    assert any(ev.get("title") == "CP Practice" for ev in next_events)
    expect(section.get_by_text("CP Practice").first).to_be_visible()


def test_t1_f1_08_conflict_warning_on_overlapping_slot(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F1-08: Overlapping slots return check-conflict matches and show UI conflict warning."""
    from playwright.sync_api import expect

    _seed_timetable_event(
        api_client,
        title="Study A",
        category="study",
        day_of_week=0,
        start_minutes=540,
        end_minutes=630,
    )

    conflict_resp = api_client.post(
        "/api/v2/timetable/check-conflict",
        json={
            "day_of_week": 0,
            "event_date": day_iso_in_current_week(0),
            "start_minutes": 600,
            "end_minutes": 660,
        },
    )
    assert conflict_resp.status_code == 200, conflict_resp.text
    conflicts = conflict_resp.json().get("conflicts", [])
    assert any(c.get("title") == "Study A" for c in conflicts)

    # Also seed Study B overlapping Study A and check UI renders conflict warning/indicator
    _seed_timetable_event(
        api_client,
        title="Study B",
        category="study",
        day_of_week=0,
        start_minutes=600,
        end_minutes=660,
    )

    page.goto("/", wait_until="networkidle")
    section = page.locator("#section-timetable")
    expect(section.get_by_text("Study A").first).to_be_visible()
    expect(section.get_by_text("Study B").first).to_be_visible()
    conflict_banner = section.locator(
        '[class*="conflict"], [data-conflict="true"], [data-testid*="conflict"]'
    ).or_(section.get_by_text(re.compile(r"conflict|overlap", re.I)))
    assert conflict_banner.count() > 0
