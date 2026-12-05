"""Tier 1 Feature Coverage — F2: Dashboard War Room Parity & Academic Widgets (7 tests)."""

from __future__ import annotations

import datetime
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx
import psycopg

from v2.tests.e2e.conftest import to_asyncpg_dsn
from v2.tests.e2e.helpers import assertions, fixtures_data
from v2.tests.e2e.tier1 import future_ist_iso, now_ist, past_ist_iso

if TYPE_CHECKING:
    from playwright.sync_api import Page


def _seed_inbox_item(db_url: str, **overrides: Any) -> dict[str, Any]:
    item = fixtures_data.make_inbox_item(**overrides)
    now_iso = now_ist().isoformat()
    with psycopg.connect(to_asyncpg_dsn(db_url)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO inbox_items (
                    id, msg_id, subject, sender, snippet, guessed_date, course,
                    status, created_at, updated_at, body, category, confidence, html_body, attachments
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (id) DO UPDATE SET
                    subject = EXCLUDED.subject,
                    html_body = EXCLUDED.html_body,
                    status = EXCLUDED.status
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
    return item


def test_t1_f2_01_dynamic_intern_countdown_target(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F2-01: Intern countdown reflects configured target date with ticking D/H/M/S."""
    from playwright.sync_api import expect

    target_date = (now_ist().date() + datetime.timedelta(days=45)).isoformat()
    cfg_resp = api_client.post(
        "/api/v2/config",
        json={"intern_target_date": target_date, "intern_target_label": "Quant Internship"},
    )
    assert cfg_resp.status_code in (200, 201), cfg_resp.text

    page.goto("/", wait_until="networkidle")
    card = page.locator("#warRoomCountdownCard")
    expect(card).to_be_visible()
    digits = card.locator(".digit-num")
    assert digits.count() >= 4
    card_text = card.inner_text()
    assert target_date in card_text or "Quant Internship" in card_text or "44" in card_text or "45" in card_text


def test_t1_f2_02_inbox_list_dompurify_preview_and_dismiss_save(
    page: Page,
    api_client: httpx.Client,
    e2e_db_url: str,
) -> None:
    """T1-F2-02: Inbox displays sanitized HTML preview via DOMPurify and persists dismiss."""
    from playwright.sync_api import expect

    item = _seed_inbox_item(
        e2e_db_url,
        id="inbox-f2-02",
        msg_id="<f2-02@iitr.ac.in>",
        subject="Midterm Exam Notice",
        html_body='<p><b>Exam</b> tomorrow<img src=x onerror="window.__xss=1"></p>',
    )

    inbox_resp = api_client.get("/api/v2/inbox")
    assert inbox_resp.status_code == 200, inbox_resp.text
    assert item["subject"] in inbox_resp.text

    page.goto("/", wait_until="networkidle")
    inbox_section = page.locator("#section-inbox")
    expect(inbox_section).to_be_visible()
    row = inbox_section.get_by_text("Midterm Exam Notice").first
    expect(row).to_be_visible()
    row.click()

    bold_exam = page.locator("b", has_text="Exam").first
    expect(bold_exam).to_be_visible()
    assertions.assert_no_xss(page)

    dismiss_btn = page.get_by_role("button", name=re.compile(r"Dismiss|Archive", re.I)).first
    with page.expect_response(
        lambda r: "/api/v2/inbox" in r.url and r.request.method in ("POST", "PATCH")
    ) as resp_info:
        dismiss_btn.click()
    assert resp_info.value.status == 200

    page.reload(wait_until="networkidle")
    expect(page.locator("#section-inbox").get_by_text("Midterm Exam Notice")).to_have_count(0)


def test_t1_f2_03_inbox_quick_schedule_to_deadline_or_timetable(
    page: Page,
    api_client: httpx.Client,
    e2e_db_url: str,
) -> None:
    """T1-F2-03: Scheduling an inbox item creates a persisted deadline or timetable event."""
    from playwright.sync_api import expect

    _seed_inbox_item(
        e2e_db_url,
        id="inbox-f2-03",
        msg_id="<f2-03@iitr.ac.in>",
        subject="CSC-203 Quiz 2",
        guessed_date=future_ist_iso(days=2),
        course="CSC-203",
    )

    page.goto("/", wait_until="networkidle")
    row = page.locator("#section-inbox").get_by_text("CSC-203 Quiz 2").first
    expect(row).to_be_visible()
    row.click()

    sched_btn = page.get_by_role(
        "button", name=re.compile(r"Add to Deadlines|Schedule|Approve|Create Deadline", re.I)
    ).first
    expect(sched_btn).to_be_visible()
    with page.expect_response(
        lambda r: (
            "/api/v2/deadlines" in r.url
            or "/api/v2/timetable/events" in r.url
            or "/api/v2/inbox" in r.url
        )
        and r.request.method == "POST"
    ) as resp_info:
        sched_btn.click()
        confirm_btn = page.get_by_role("button", name=re.compile(r"Confirm|Save", re.I))
        if confirm_btn.count() > 0 and confirm_btn.first.is_visible():
            confirm_btn.first.click()
    assert resp_info.value.status in (200, 201)

    page.reload(wait_until="networkidle")
    dl_resp = api_client.get("/api/v2/deadlines")
    assert dl_resp.status_code == 200
    assert "CSC-203 Quiz 2" in dl_resp.text or page.locator("#section-deadlines").get_by_text("CSC-203 Quiz 2").count() > 0


def test_t1_f2_04_contests_badges_filter_tabs_and_quick_add_event(
    page: Page,
    api_client: httpx.Client,
    e2e_server: dict[str, Any],
) -> None:
    """T1-F2-04: Contests section displays platform badges, filters by platform, and supports + Event."""
    from playwright.sync_api import expect

    runtime_dir = Path(e2e_server["data_dir"]) / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    cf_time = now_ist() + datetime.timedelta(days=1)
    cc_time = now_ist() + datetime.timedelta(days=2)
    ac_time = now_ist() + datetime.timedelta(days=3)

    contests_payload = {
        "contests": [
            fixtures_data.make_contest(
                platform="Codeforces",
                platform_id="codeforces",
                name="CF E2E Round 100",
                start_epoch=int(cf_time.timestamp()),
                start_time_ist=cf_time.isoformat(),
            ),
            fixtures_data.make_contest(
                platform="CodeChef",
                platform_id="codechef",
                name="CC Starters E2E",
                start_epoch=int(cc_time.timestamp()),
                start_time_ist=cc_time.isoformat(),
                url="https://www.codechef.com/contests",
            ),
            fixtures_data.make_contest(
                platform="AtCoder",
                platform_id="atcoder",
                name="ABC E2E 400",
                start_epoch=int(ac_time.timestamp()),
                start_time_ist=ac_time.isoformat(),
                url="https://atcoder.jp/contests",
            ),
        ],
        "updated_at": now_ist().isoformat(),
    }
    (runtime_dir / "contests_cache.json").write_text(
        json.dumps(contests_payload), encoding="utf-8"
    )

    resp = api_client.get("/api/v2/contests")
    assert resp.status_code == 200

    page.goto("/", wait_until="networkidle")
    contests_sec = page.locator("#section-contests")
    expect(contests_sec).to_be_visible()
    expect(contests_sec.get_by_text("CF E2E Round 100").first).to_be_visible()

    cf_tab = contests_sec.get_by_role("button", name=re.compile(r"^CF\b|Codeforces", re.I)).first
    cf_tab.click()
    expect(contests_sec.get_by_text("CF E2E Round 100").first).to_be_visible()
    expect(contests_sec.get_by_text("CC Starters E2E")).to_have_count(0)

    plus_event_btn = contests_sec.get_by_role("button", name=re.compile(r"\+\s*Event", re.I)).first
    with page.expect_response(
        lambda r: ("/api/v2/deadlines" in r.url or "/api/v2/timetable/events" in r.url)
        and r.request.method == "POST"
    ) as post_info:
        plus_event_btn.click()
    assert post_info.value.status in (200, 201)


def test_t1_f2_05_deadlines_datetime_local_countdown_badge_toggle_delete(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F2-05: Deadlines show relative/OVERDUE countdown badges and persist toggle/delete."""
    from playwright.sync_api import expect

    # Seed an overdue deadline via API
    overdue_resp = api_client.post(
        "/api/v2/deadlines",
        json=fixtures_data.make_deadline(
            title="Past Due Quiz",
            course="CSC-201",
            due_date=past_ist_iso(hours=2),
        ),
    )
    assert overdue_resp.status_code in (200, 201)

    page.goto("/", wait_until="networkidle")
    dl_sec = page.locator("#section-deadlines")
    expect(dl_sec).to_be_visible()
    expect(dl_sec.get_by_text(re.compile(r"OVERDUE", re.I)).first).to_be_visible()

    # Create a +2h deadline via UI modal
    dl_sec.get_by_role("button", name=re.compile(r"\+\s*Add", re.I)).first.click()
    title_in = page.get_by_label(re.compile(r"Title", re.I)).or_(
        page.get_by_placeholder(re.compile(r"title|deadline", re.I))
    ).first
    title_in.fill("Upcoming Assignment")

    course_in = page.get_by_label(re.compile(r"Course", re.I)).first
    if course_in.count() > 0 and course_in.is_visible():
        course_in.fill("CSC-201")

    due_dt = (now_ist() + datetime.timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
    dt_input = page.locator('input[type="datetime-local"]').first
    expect(dt_input).to_be_visible()
    dt_input.fill(due_dt)

    with page.expect_response(
        lambda r: "/api/v2/deadlines" in r.url and r.request.method == "POST"
    ) as create_info:
        page.get_by_role("button", name=re.compile(r"Save|Add|Create", re.I)).last.click()
    assert create_info.value.status in (200, 201)

    item_row = dl_sec.locator(".deadline-item", has_text="Upcoming Assignment").first
    expect(item_row).to_be_visible()
    expect(item_row.locator(".event-countdown").first).to_contain_text(re.compile(r"\d+[hm]", re.I))

    # Toggle complete
    checkbox = item_row.locator(".deadline-checkbox, input[type='checkbox']").first
    with page.expect_response(
        lambda r: "/api/v2/deadlines/" in r.url and "/toggle" in r.url
    ) as toggle_info:
        checkbox.click()
    assert toggle_info.value.status == 200

    page.reload(wait_until="networkidle")
    reloaded_row = page.locator("#section-deadlines .deadline-item", has_text="Upcoming Assignment").first
    expect(reloaded_row).to_be_visible()

    # Delete
    del_btn = reloaded_row.locator(".delete-dl-btn").or_(
        reloaded_row.get_by_role("button", name=re.compile(r"Delete|×", re.I))
    ).first
    with page.expect_response(
        lambda r: "/api/v2/deadlines/" in r.url and r.request.method == "DELETE"
    ) as del_info:
        del_btn.click()
    assert del_info.value.status == 200
    expect(page.locator("#section-deadlines .deadline-item", has_text="Upcoming Assignment")).to_have_count(0)


def test_t1_f2_06_editable_course_links_crud_and_safe_launch(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F2-06: Course Links modal edits course URL in Postgres and renders noopener,noreferrer links."""
    from playwright.sync_api import expect

    api_client.post(
        "/api/v2/courses",
        json=fixtures_data.make_course(code="CSC-201", name="COA", url="https://iitr.ac.in/old"),
    )

    page.goto("/", wait_until="networkidle")
    page.get_by_role("button", name=re.compile(r"Course Links", re.I)).first.click()

    url_input = page.locator('input[value*="iitr.ac.in"], input[name*="url" i], input[type="url"]').first
    expect(url_input).to_be_visible()
    url_input.fill("https://iitr.ac.in/csc201")

    with page.expect_response(
        lambda r: "/api/v2/courses" in r.url and r.request.method == "POST"
    ) as save_info:
        page.get_by_role("button", name=re.compile(r"Save|Update", re.I)).last.click()
    assert save_info.value.status in (200, 201)

    page.reload(wait_until="networkidle")
    courses_resp = api_client.get("/api/v2/courses")
    assert courses_resp.status_code == 200
    assert courses_resp.json()["courses"]["CSC-201"]["url"] == "https://iitr.ac.in/csc201"

    link = page.locator('a[href="https://iitr.ac.in/csc201"]').first
    if link.count() > 0:
        assert link.get_attribute("target") == "_blank"
        rel_tokens = set((link.get_attribute("rel") or "").lower().split())
        assert {"noopener", "noreferrer"} <= rel_tokens


def test_t1_f2_07_daily_quote_and_quick_capture_persistence(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F2-07: Daily quote renders on Dashboard and quick capture notes persist in Postgres."""
    quote_resp = api_client.get("/api/v2/quote/daily")
    assert quote_resp.status_code == 200, quote_resp.text
    q_data = quote_resp.json().get("quote", quote_resp.json())
    assert q_data.get("text")

    note_text = "Review Bellman-Ford negative cycle proof"
    cap_resp = api_client.post("/api/v2/capture", json={"content": note_text})
    assert cap_resp.status_code in (200, 201), cap_resp.text

    page.goto("/", wait_until="networkidle")
    assert len(page.locator(".countdown-quote-block").inner_text().strip()) > 0

    page.reload(wait_until="networkidle")
    list_resp = api_client.get("/api/v2/capture")
    assert list_resp.status_code == 200
    assert note_text in list_resp.text
