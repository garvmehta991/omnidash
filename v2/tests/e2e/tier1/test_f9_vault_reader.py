"""Tier 1 Feature Coverage — F9: Vault Multi-Format File Reader (7 tests)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import httpx

from v2.tests.e2e.helpers import assertions, fixtures_data

if TYPE_CHECKING:
    from playwright.sync_api import Page


def _upload(
    api_client: httpx.Client,
    filename: str,
    content: bytes,
    mime: str = "application/octet-stream",
) -> None:
    resp = api_client.post(
        "/api/v2/vault/upload",
        files={"file": (filename, content, mime)},
        data={"folder": ""},
    )
    assert resp.status_code in (200, 201), f"Upload {filename} failed: {resp.status_code} {resp.text}"


def test_t1_f9_01_markdown_katex_and_code_highlighting_reader(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F9-01: Markdown reader renders semantic headings, KaTeX math, and hljs code blocks."""
    from playwright.sync_api import expect

    _upload(api_client, "math_note.md", fixtures_data.make_markdown_katex_bytes(), "text/markdown")

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("math_note.md").first.click()

    reader = page.locator(".preview-modal-container, .omni-reader-container").first
    expect(reader).to_be_visible()
    expect(reader.locator("h1", has_text="Shor Quantum Algorithm").first).to_be_visible()
    expect(reader.locator(".katex").first).to_be_visible()
    expect(reader.locator("pre code.hljs, pre code[class*='language-']").first).to_be_visible()

    external_requests: list[str] = getattr(page, "external_requests", [])
    assertions.assert_no_external_cdn_requests(external_requests)
    page_errors: list[str] = getattr(page, "page_errors", [])
    assert not page_errors, f"Page errors: {page_errors}"


def test_t1_f9_02_source_code_reader_cpp_hpp(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F9-02: Source code reader handles .cpp and .hpp with syntax highlight & Copy button."""
    from playwright.sync_api import expect

    cpp_code = b"#include \"defs.hpp\"\nint main() { return MOD; }\n"
    hpp_code = b"#pragma once\nconstexpr int MOD = 1000000007;\n"
    _upload(api_client, "solver.cpp", cpp_code, "text/plain")
    _upload(api_client, "defs.hpp", hpp_code, "text/plain")

    api_hpp = api_client.get("/api/v2/vault/file?path=defs.hpp")
    assert api_hpp.status_code == 200, api_hpp.text
    assert api_hpp.json().get("is_text") is True
    assert "MOD" in api_hpp.json().get("content", "")

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("solver.cpp").first.click()
    reader = page.locator(".preview-modal-container, .omni-reader-container").first
    expect(reader).to_be_visible()
    expect(reader.locator("pre code").first).to_contain_text("main")
    expect(reader.get_by_role("button", name=re.compile(r"Copy", re.I)).first).to_be_visible()


def test_t1_f9_03_structured_csv_table_and_json_viewer(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F9-03: CSV renders HTML table (thead+tbody) and JSON renders structured viewer."""
    from playwright.sync_api import expect

    _upload(api_client, "grades.csv", fixtures_data.make_csv_bytes(), "text/csv")
    _upload(api_client, "meta.json", fixtures_data.make_json_bytes(), "application/json")

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("grades.csv").first.click()
    reader = page.locator(".preview-modal-container, .omni-reader-container").first
    expect(reader).to_be_visible()
    expect(reader.locator("table thead").first).to_be_visible()
    expect(reader.locator("table tbody td", has_text="CSC-201").first).to_be_visible()

    page.keyboard.press("Escape")
    page.get_by_text("meta.json").first.click()
    reader = page.locator(".preview-modal-container, .omni-reader-container").first
    expect(reader).to_be_visible()
    expect(reader).to_contain_text("omnidash-v2")


def test_t1_f9_04_image_viewer_with_zoom_controls(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F9-04: Image viewer loads PNG via /vault/ with naturalWidth > 0 and zoom controls."""
    from playwright.sync_api import expect

    _upload(api_client, "diagram.png", fixtures_data.make_png_bytes(16, 16), "image/png")

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("diagram.png").first.click()

    reader = page.locator(".preview-modal-container, .omni-reader-container").first
    expect(reader).to_be_visible()
    img = reader.locator('img[src*="/vault/diagram.png"]').first
    expect(img).to_be_visible()
    assert img.evaluate("el => el.complete && el.naturalWidth > 0") is True

    zoom_ctrl = reader.get_by_role("button", name=re.compile(r"Zoom|\+|Fit", re.I)).first
    expect(zoom_ctrl).to_be_visible()


def test_t1_f9_05_pdf_omnireader_local_pdfjs_and_controls(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F9-05: PDF OmniReader renders canvas pages locally via PDF.js with theme/search/zoom."""
    from playwright.sync_api import expect

    _upload(api_client, "slides.pdf", fixtures_data.make_pdf_bytes(), "application/pdf")

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("slides.pdf").first.click()

    omni = page.locator(".omni-reader-container, .preview-modal-container").first
    expect(omni).to_be_visible()
    assertions.assert_modal_contrast(
        page,
        ".omni-reader-container, .preview-modal-container",
        ".omni-reader-overlay, .preview-modal-overlay, .modal-backdrop",
    )

    canvas = omni.locator("canvas").first
    expect(canvas).to_be_visible()
    c_box = canvas.bounding_box()
    assert c_box is not None and c_box["width"] > 0 and c_box["height"] > 0

    for ctrl_pat in (r"Zoom|\+", r"Rotate", r"Night|Sepia|Day|Theme"):
        expect(omni.get_by_role("button", name=re.compile(ctrl_pat, re.I)).first).to_be_visible()

    external_requests: list[str] = getattr(page, "external_requests", [])
    assertions.assert_no_external_cdn_requests(external_requests)
    page_errors: list[str] = getattr(page, "page_errors", [])
    assert not page_errors, f"Page errors: {page_errors}"


def test_t1_f9_06_sandboxed_html_file_preview(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F9-06: HTML preview renders inside an empty-sandbox iframe blocking script execution."""
    from playwright.sync_api import expect

    html_doc = b'<h2>Summary</h2><p>OK</p><script>window.__xss=1</script>'
    _upload(api_client, "report.html", html_doc, "text/html")

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("report.html").first.click()

    reader = page.locator(".preview-modal-container, .omni-reader-container").first
    expect(reader).to_be_visible()
    iframe = reader.locator("iframe[sandbox]").first
    expect(iframe).to_be_visible()
    assert (iframe.get_attribute("sandbox") or "").strip() == ""
    assertions.assert_no_xss(page)


def test_t1_f9_07_audio_video_media_preview(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F9-07: Audio file renders native <audio controls> preview bound to /vault/."""
    from playwright.sync_api import expect

    _upload(api_client, "tone.wav", fixtures_data.make_wav_bytes(), "audio/wav")

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("tone.wav").first.click()

    reader = page.locator(".preview-modal-container, .omni-reader-container").first
    expect(reader).to_be_visible()
    audio = reader.locator("audio[controls]").first
    expect(audio).to_be_visible()
    src = audio.get_attribute("src") or audio.locator("source").first.get_attribute("src") or ""
    assert "/vault/tone.wav" in src
