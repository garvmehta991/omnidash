"""Tier 1 Feature Coverage — F7: Categorized Popups, Contrast Invariant & v1 Visual Parity (7 tests)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import httpx

from v2.tests.e2e.helpers import assertions, fixtures_data

if TYPE_CHECKING:
    from playwright.sync_api import Page


def test_t1_f7_01_command_palette_categorized_sections_and_show_hide(
    page: Page,
) -> None:
    """T1-F7-01: Ctrl+K CommandPalette groups items into categories with working Show/Hide."""
    from playwright.sync_api import expect

    page.goto("/", wait_until="networkidle")
    page.keyboard.press("Control+k")

    palette = page.locator(".od-palette-modal, [role='dialog']").first
    expect(palette).to_be_visible()

    for category_pat in (r"Navigation", r"Timer", r"Arena"):
        expect(palette.get_by_text(re.compile(category_pat, re.I)).first).to_be_visible()

    hide_btn = palette.get_by_role("button", name=re.compile(r"^\s*Hide\s*$", re.I)).first
    expect(hide_btn).to_be_visible()
    before_items = palette.locator(".command-palette-item, [role='option'], button").count()
    hide_btn.click()

    show_btn = palette.get_by_role("button", name=re.compile(r"^\s*Show\s*$", re.I)).first
    expect(show_btn).to_be_visible()
    after_hide_items = palette.locator(".command-palette-item, [role='option'], button").count()
    assert after_hide_items < before_items

    show_btn.click()
    after_show_items = palette.locator(".command-palette-item, [role='option'], button").count()
    assert after_show_items == before_items


def test_t1_f7_02_global_shortcuts_help_modal_categorized_show_hide(
    page: Page,
) -> None:
    """T1-F7-02: ? / F1 opens Global Shortcuts Help modal with categorized Show/Hide toggles."""
    from playwright.sync_api import expect

    page.goto("/", wait_until="networkidle")
    page.keyboard.press("Shift+/")

    modal = page.locator("#globalHelpModal, .global-help-card").first
    expect(modal).to_be_visible()

    for group_pat in (r"Navigation", r"Timer", r"Arena", r"Vault"):
        expect(modal.get_by_text(re.compile(group_pat, re.I)).first).to_be_visible()

    hide_btn = modal.get_by_role("button", name=re.compile(r"^\s*Hide\s*$", re.I)).first
    expect(hide_btn).to_be_visible()
    hide_btn.click()

    show_btn = modal.get_by_role("button", name=re.compile(r"^\s*Show\s*$", re.I)).first
    expect(show_btn).to_be_visible()
    show_btn.click()

    page.keyboard.press("Escape")
    expect(modal).to_be_hidden()


def test_t1_f7_03_all_popups_frame_solid_and_backdrop_translucent(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F7-03: Every popup frame computes alpha=1 dark over translucent backdrop (0 < alpha < 1)."""
    # 1. Dashboard (/) — CommandPalette, ShortcutsHelp, Ritual Tray, Add Deadline, Course Links
    page.goto("/", wait_until="networkidle")

    page.keyboard.press("Control+k")
    assertions.assert_modal_contrast(
        page,
        ".od-palette-modal, [role='dialog']",
        ".od-palette-backdrop, .fixed.inset-0",
    )
    page.keyboard.press("Escape")

    page.keyboard.press("Shift+/")
    assertions.assert_modal_contrast(
        page,
        ".global-help-card, #globalHelpModal .od-panel, #globalHelpModal [role='dialog']",
        ".global-help-overlay, #globalHelpModal",
    )
    page.keyboard.press("Escape")

    page.locator(".od-nav__ritual-btn").click()
    assertions.assert_modal_contrast(
        page,
        ".modal-backdrop .od-panel, .ritual-modal, [role='dialog']",
        ".modal-backdrop",
    )
    page.keyboard.press("Escape")

    page.locator("#section-deadlines").get_by_role("button", name=re.compile(r"\+\s*Add", re.I)).first.click()
    assertions.assert_modal_contrast(
        page,
        ".modal-backdrop .od-panel, .modal-dialog, [role='dialog']",
        ".modal-backdrop",
    )
    page.keyboard.press("Escape")

    page.get_by_role("button", name=re.compile(r"Course Links", re.I)).first.click()
    assertions.assert_modal_contrast(
        page,
        ".modal-backdrop .od-panel, .modal-dialog, [role='dialog']",
        ".modal-backdrop",
    )
    page.keyboard.press("Escape")

    # 2. Profile (/profile) — Edit Profile & Add Project
    page.goto("/profile", wait_until="networkidle")
    page.locator(".avatar-pencil-btn").or_(
        page.get_by_role("button", name=re.compile(r"Edit Profile", re.I))
    ).first.click()
    assertions.assert_modal_contrast(
        page,
        "#handleModalBackdrop .modal-card, #handleModalBackdrop .modal-dialog, [role='dialog']",
        "#handleModalBackdrop",
    )
    page.keyboard.press("Escape")

    page.locator(".od-tabs").get_by_text(re.compile(r"Projects", re.I)).first.click()
    page.get_by_role("button", name=re.compile(r"Add Project", re.I)).first.click()
    assertions.assert_modal_contrast(
        page,
        ".modal-backdrop .modal-card, .modal-backdrop .od-panel, [role='dialog']",
        ".modal-backdrop",
    )
    page.keyboard.press("Escape")

    # 3. Arena (/arena) — + Custom timer popover
    page.goto("/arena", wait_until="networkidle")
    page.locator(".timer-custom-btn").first.click()
    assertions.assert_modal_contrast(page, ".timer-custom-popover")
    page.keyboard.press("Escape")

    # 4. Vault (/vault) — File preview modal
    api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("contrast_note.md", b"# Contrast Check\n\nOK\n", "text/markdown")},
        data={"folder": ""},
    )
    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("contrast_note.md").first.click()
    assertions.assert_modal_contrast(
        page,
        ".preview-modal-container, .omni-reader-container, [role='dialog']",
        ".preview-modal-overlay, .omni-reader-overlay, .modal-backdrop",
    )


def test_t1_f7_04_v1_body_data_section_and_radial_tints_all_routes(
    page: Page,
) -> None:
    """T1-F7-04: All 5 routes set body[data-section], --section-color, and unobscured radial tint."""
    route_sections = (
        ("/", "dashboard"),
        ("/profile", "profile"),
        ("/arena", "arena"),
        ("/vault", "vault"),
        ("/reference", "reference"),
    )
    for route, section in route_sections:
        page.goto(route, wait_until="networkidle")
        assertions.assert_section_theme(page, section, expect_radial=True)


def test_t1_f7_05_self_hosted_fonts_and_vendor_assets_zero_external_cdns(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F7-05: All routes, KaTeX puzzles, and Vault MD/PDF make zero external CDN requests."""
    api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("katex_local.md", fixtures_data.make_markdown_katex_bytes(), "text/markdown")},
        data={"folder": ""},
    )
    api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("local_doc.pdf", fixtures_data.make_pdf_bytes(), "application/pdf")},
        data={"folder": ""},
    )

    for route in ("/", "/profile", "/arena", "/vault", "/reference"):
        page.goto(route, wait_until="networkidle")

    page.goto("/arena", wait_until="networkidle")
    page.locator(".arena-nav-pills").get_by_role("button", name=re.compile(r"Puzzles", re.I)).first.click()
    page.wait_for_timeout(300)

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("katex_local.md").first.click()
    page.keyboard.press("Escape")
    page.get_by_text("local_doc.pdf").first.click()
    page.wait_for_timeout(300)

    external_requests: list[str] = getattr(page, "external_requests", [])
    assertions.assert_no_external_cdn_requests(external_requests)
    page_errors: list[str] = getattr(page, "page_errors", [])
    assert not page_errors, f"Page errors: {page_errors}"


def test_t1_f7_06_alt_number_route_switching_and_reference_route(
    page: Page,
) -> None:
    """T1-F7-06: Alt+1..4 switches between core sections and /reference renders cleanly."""
    page.goto("/", wait_until="networkidle")

    page.keyboard.press("Alt+2")
    page.wait_for_url(re.compile(r"/profile"))
    page.keyboard.press("Alt+3")
    page.wait_for_url(re.compile(r"/arena"))
    page.keyboard.press("Alt+4")
    page.wait_for_url(re.compile(r"/vault"))
    page.keyboard.press("Alt+1")
    page.wait_for_url(re.compile(r"/$"))

    page.goto("/reference", wait_until="networkidle")
    assertions.assert_section_theme(page, "reference", expect_radial=True)
    page_errors: list[str] = getattr(page, "page_errors", [])
    assert not page_errors, f"Page errors: {page_errors}"


def test_t1_f7_07_dashboard_kiosk_header_greeting_and_live_status_pill(
    page: Page,
) -> None:
    """T1-F7-07: Dashboard .kiosk-header renders dynamic time-of-day greeting, clock & #liveStatusPill."""
    from playwright.sync_api import expect

    page.goto("/", wait_until="networkidle")
    kiosk = page.locator(".kiosk-header")
    expect(kiosk).to_be_visible()

    expect(kiosk.locator(".dashboard-greeting")).to_contain_text(
        re.compile(r"Good\s+(Morning|Afternoon|Evening)|Late\s+Night", re.I)
    )
    expect(kiosk.locator(".digital-clock")).to_be_visible()

    live_pill = page.locator("#liveStatusPill")
    expect(live_pill).to_be_visible()
    assert len(live_pill.inner_text().strip()) > 0
