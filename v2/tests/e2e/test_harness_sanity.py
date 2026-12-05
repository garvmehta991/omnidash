"""Harness sanity tests for OmniDash v2 E2E infrastructure (no Postgres required)."""

from __future__ import annotations

import csv
import io
import json
import re
import wave
import zipfile
from pathlib import Path

import httpx
import pytest

from v2.tests.e2e.conftest import (
    DEFAULT_E2E_DB_URL,
    _compute_v1_baseline,
    resolve_e2e_db_url,
    to_asyncpg_dsn,
    validate_e2e_db_url,
)
from v2.tests.e2e.helpers import assertions, fixtures_data

SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")


def test_validate_e2e_db_url_accepts_omnidash_test_and_normalizes_dsn() -> None:
    valid_urls = [
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/omnidash_test",
        "postgresql+psycopg://omnidash:secret@localhost:5432/omnidash_test",
        "postgresql+psycopg2://omnidash:secret@127.0.0.1:5432/omnidash_test",
        "postgresql://omnidash:omnidash@127.0.0.1:5432/omnidash_test",
    ]
    for url in valid_urls:
        assert validate_e2e_db_url(url) == url
        dsn = to_asyncpg_dsn(url)
        assert dsn.startswith("postgresql://")
        assert dsn.endswith("/omnidash_test")


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "   ",
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/omnidash_v2",
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/postgres",
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/",
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/omnidash_test/",
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/omnidash_test/extra",
        "postgresql+evil://omnidash:omnidash@127.0.0.1:5432/omnidash_test",
        "postgresql+sqlite://omnidash:omnidash@127.0.0.1:5432/omnidash_test",
        "postgresql+asyncpg://omnidash:omnidash@db.example.com:5432/omnidash_test",
        "sqlite:///tmp/omnidash_test.db",
        "sqlite+aiosqlite:////home/insan/omnidash/data/runtime/omnidash.db",
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/omnidash_test?x=data/runtime",
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/omnidash_test?x=data\\runtime",
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/omnidash_test?dbname=omnidash_v2",
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/omnidash_test?host=evil.com",
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/omnidash_test?hostaddr=1.2.3.4",
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/omnidash_test?options=-csearch_path=evil",
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/omnidash_test?service=prod",
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/omnidash_test?servicefile=/tmp/pg",
    ],
)
def test_validate_e2e_db_url_rejects_non_test_or_unsafe_urls(bad_url: str) -> None:
    with pytest.raises(RuntimeError):
        validate_e2e_db_url(bad_url)


def test_resolve_e2e_db_url_priority_and_dotenv_parsing(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# Synthetic test dotenv\n"
        "OMNIDASH_V2_DATABASE_URL='postgresql+asyncpg://omnidash:prod@127.0.0.1:5432/omnidash_v2'\n"
        'export OMNIDASH_TEST_DATABASE_URL="postgresql+asyncpg://omnidash:fromfile@127.0.0.1:5432/omnidash_test" # inline comment\n',
        encoding="utf-8",
    )

    # 1. OMNIDASH_V2_DATABASE_URL wins
    assert (
        resolve_e2e_db_url(
            env={
                "OMNIDASH_V2_DATABASE_URL": "postgresql+asyncpg://omnidash:v2@127.0.0.1:5432/omnidash_test",
                "OMNIDASH_TEST_DATABASE_URL": "postgresql+asyncpg://omnidash:t1@127.0.0.1:5432/omnidash_test",
            },
            env_file=env_file,
        )
        == "postgresql+asyncpg://omnidash:v2@127.0.0.1:5432/omnidash_test"
    )

    # 2. OMNIDASH_TEST_DATABASE_URL env wins over .env
    assert (
        resolve_e2e_db_url(
            env={
                "OMNIDASH_TEST_DATABASE_URL": "postgresql+asyncpg://omnidash:t1@127.0.0.1:5432/omnidash_test",
            },
            env_file=env_file,
        )
        == "postgresql+asyncpg://omnidash:t1@127.0.0.1:5432/omnidash_test"
    )

    # 3. .env OMNIDASH_TEST_DATABASE_URL wins over DEFAULT_E2E_DB_URL
    assert (
        resolve_e2e_db_url(env={}, env_file=env_file)
        == "postgresql+asyncpg://omnidash:fromfile@127.0.0.1:5432/omnidash_test"
    )

    # 4. Fallback to DEFAULT_E2E_DB_URL when neither env nor .env defines it
    assert (
        resolve_e2e_db_url(env={}, env_file=tmp_path / "missing.env")
        == DEFAULT_E2E_DB_URL
    )


def test_compute_v1_baseline_ignores_zero_byte_wal_but_hashes_nonempty_wal(
    tmp_path: Path,
) -> None:
    rt = tmp_path / "runtime"
    vault = tmp_path / "vault"
    rt.mkdir()
    vault.mkdir()
    (rt / "omnidash.db").write_bytes(b"sqlite-db-bytes")
    (rt / "config.json").write_text('{"ok": true}\n', encoding="utf-8")

    base_absent = _compute_v1_baseline(runtime_dir=rt, user_vault_dir=vault)
    assert "data/runtime/omnidash.db" in base_absent
    assert "data/runtime/omnidash.db-wal" not in base_absent

    # Creating a 0-byte -wal file must produce the exact same baseline
    wal_path = rt / "omnidash.db-wal"
    wal_path.write_bytes(b"")
    base_zero = _compute_v1_baseline(runtime_dir=rt, user_vault_dir=vault)
    assert base_zero == base_absent

    # Writing non-empty WAL bytes must be recorded and detected
    wal_path.write_bytes(b"wal-frame-1")
    base_nonempty_1 = _compute_v1_baseline(runtime_dir=rt, user_vault_dir=vault)
    assert "data/runtime/omnidash.db-wal" in base_nonempty_1
    assert SHA256_HEX_RE.match(base_nonempty_1["data/runtime/omnidash.db-wal"])
    assert base_nonempty_1 != base_zero

    # Modifying non-empty WAL bytes must change its SHA-256
    wal_path.write_bytes(b"wal-frame-2")
    base_nonempty_2 = _compute_v1_baseline(runtime_dir=rt, user_vault_dir=vault)
    assert (
        base_nonempty_2["data/runtime/omnidash.db-wal"]
        != base_nonempty_1["data/runtime/omnidash.db-wal"]
    )


def test_isolated_paths_outside_v1_runtime_and_has_vault_sentinel(
    isolated_paths: dict[str, Path],
) -> None:
    v1_runtime = Path("/home/insan/omnidash/data/runtime").resolve()
    v1_vault = Path("/home/insan/omnidash/user_vault").resolve()

    for key in ("root", "data_dir", "local_vault", "ext_vault", "backup_tmp"):
        path = isolated_paths[key].resolve()
        assert path.is_dir(), f"Missing isolated dir {key}: {path}"
        assert not path.is_relative_to(v1_runtime)
        assert not path.is_relative_to(v1_vault)

    sentinel = isolated_paths["ext_vault"] / ".omnidash_vault"
    assert sentinel.is_file()


def test_v1_baseline_checksums_populated_with_sha256_digests(
    v1_baseline_checksums: dict[str, str],
) -> None:
    assert "user_vault_manifest" in v1_baseline_checksums
    assert "data/runtime/omnidash.db" in v1_baseline_checksums
    assert any(
        k.startswith("data/runtime/") and k.endswith(".json")
        for k in v1_baseline_checksums
    )
    for key, digest in v1_baseline_checksums.items():
        assert SHA256_HEX_RE.match(digest), f"Invalid SHA-256 for {key}: {digest!r}"


def test_local_probe_server_ok_degraded_and_slow(
    local_probe_server: dict[str, str],
) -> None:
    ok_resp = httpx.get(local_probe_server["ok_url"], timeout=2.0)
    assert ok_resp.status_code == 200
    assert ok_resp.json()["status"] == "ok"

    ok_head = httpx.head(local_probe_server["ok_url"], timeout=2.0)
    assert ok_head.status_code == 200

    deg_resp = httpx.get(local_probe_server["degraded_url"], timeout=2.0)
    assert deg_resp.status_code == 503
    assert deg_resp.json()["status"] == "degraded"

    with pytest.raises(httpx.ReadTimeout):
        httpx.get(local_probe_server["slow_url"], timeout=0.3)

    fast_slow_resp = httpx.get(
        f"{local_probe_server['slow_url']}?delay=0.05", timeout=2.0
    )
    assert fast_slow_resp.status_code == 200


def test_parse_rgba_variants_and_invalid_inputs() -> None:
    assert assertions.parse_rgba("transparent") == (0, 0, 0, 0.0)
    assert assertions.parse_rgba("rgb(17, 18, 20)") == (17, 18, 20, 1.0)
    assert assertions.parse_rgba("rgba(11, 12, 14, 0.85)") == (11, 12, 14, 0.85)
    assert assertions.parse_rgba("rgba(17, 18, 20, .85)") == (17, 18, 20, 0.85)
    assert assertions.parse_rgba("rgb(0 255 136 / 0.5)") == (0, 255, 136, 0.5)
    assert assertions.parse_rgba("rgb(11 12 14 / 85%)") == (11, 12, 14, 0.85)
    assert assertions.parse_rgba("rgb(100%, 0%, 50%)") == (255, 0, round(50.0 * 2.55), 1.0)
    assert assertions.parse_rgba("color(srgb 0 1 0.5 / 0.4)") == (0, 255, 128, 0.4)
    assert assertions.parse_rgba("color(srgb 0 0 0 / 1e-4)") == (0, 0, 0, 1e-4)
    assert assertions.parse_rgba("#111214") == (17, 18, 20, 1.0)
    assert assertions.parse_rgba("#1234") == (17, 34, 51, round(0x44 / 255.0, 4))

    for bad in ("", "not-a-color", "hsl(0, 100%, 50%)"):
        with pytest.raises(ValueError):
            assertions.parse_rgba(bad)


def test_assert_no_external_cdn_requests_and_two_thirds_ratios() -> None:
    assertions.assert_no_external_cdn_requests(
        [
            "http://127.0.0.1:5001/assets/index.js",
            "http://localhost:8000/api/v2/vitals",
            "ws://127.0.0.1:5001/ws/live",
            "data:image/png;base64,AAAA",
            "blob:http://127.0.0.1:5001/1234",
            "about:blank",
            "/assets/local.js",
        ]
    )

    for external in (
        "https://fonts.googleapis.com/css2?family=Inter",
        "https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css",
        "//cdn.jsdelivr.net/npm/katex.js",
        "ftp://evil.com/x",
        "file:///etc/passwd",
    ):
        with pytest.raises(AssertionError):
            assertions.assert_no_external_cdn_requests([external])

    # Explicit empty allowed_hosts set must reject even localhost URLs
    with pytest.raises(AssertionError):
        assertions.assert_no_external_cdn_requests(
            ["http://127.0.0.1:5001/assets/index.js"],
            allowed_hosts=set(),
        )

    r_clk, r_hist = assertions.compute_two_thirds_ratios(1200.0, 792.0, 396.0)
    assert 0.58 <= r_clk <= 0.72
    assert 0.28 <= r_hist <= 0.40

    with pytest.raises(AssertionError):
        assertions.compute_two_thirds_ratios(1200.0, 600.0, 600.0)
    with pytest.raises(AssertionError):
        assertions.compute_two_thirds_ratios(0.0, 800.0, 400.0)


def test_fixtures_data_binary_and_text_generators() -> None:
    png = fixtures_data.make_png_bytes(width=6, height=4)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert b"IHDR" in png and b"IDAT" in png and b"IEND" in png

    pdf = fixtures_data.make_pdf_bytes(["Page One Alpha", "Page Two Beta"])
    assert pdf.startswith(b"%PDF-1.4")
    assert pdf.rstrip().endswith(b"%%EOF")
    assert pdf.count(b"/Type /Page ") == 2
    assert b"xref\n" in pdf
    # Verify byte offsets inside xref point directly to "N 0 obj"
    xref_section = pdf.split(b"xref\n", 1)[1].split(b"trailer\n", 1)[0].splitlines()
    for line in xref_section[2:]:
        offset = int(line[:10])
        assert pdf[offset : offset + 10].endswith(b" 0 obj\n") or b" 0 obj\n" in pdf[
            offset : offset + 12
        ]

    wav = fixtures_data.make_wav_bytes(duration_sec=0.1, sample_rate=8000)
    assert wav[:4] == b"RIFF" and wav[8:12] == b"WAVE"
    with wave.open(io.BytesIO(wav), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 8000
        assert wf.getnframes() == 800

    csv_bytes = fixtures_data.make_csv_bytes()
    rows = list(csv.reader(io.StringIO(csv_bytes.decode("utf-8"))))
    assert rows[0] == ["Course", "Score", "Grade"]
    assert len(rows) == 4

    json_bytes = fixtures_data.make_json_bytes()
    parsed_json = json.loads(json_bytes.decode("utf-8"))
    assert parsed_json["version"] == 2

    md_text = fixtures_data.make_markdown_katex_bytes().decode("utf-8")
    assert md_text.startswith("# Shor Quantum Algorithm")
    assert "$" in md_text and "$$" in md_text and "eigenvalue" in md_text

    xss = fixtures_data.make_xss_payloads()
    assert {"img_onerror", "script_tag", "svg_onload", "href_js"} <= set(xss.keys())
    assert "window.__xss" in xss["img_onerror"]

    valid_zip = fixtures_data.make_valid_zip_bytes()
    with zipfile.ZipFile(io.BytesIO(valid_zip), "r") as zf:
        names = zf.namelist()
        assert "Notes/Week1/lec1.md" in names
        assert all(".." not in n and not n.startswith("/") for n in names)

    slip_zip = fixtures_data.make_zip_slip_bytes("../../evil.txt", b"escape")
    with zipfile.ZipFile(io.BytesIO(slip_zip), "r") as zf:
        assert "../../evil.txt" in zf.namelist()
        assert zf.read("../../evil.txt") == b"escape"


def test_fixtures_data_seed_factories_and_overrides() -> None:
    ev = fixtures_data.make_timetable_event(title="Custom Seminar", category="study")
    assert ev["title"] == "Custom Seminar"
    assert ev["category"] == "study"
    assert isinstance(ev["day_of_week"], int)
    assert 0 <= ev["day_of_week"] <= 6
    assert ev["location"] == "APJ AKB-407"
    assert ev["event_date"] == "2026-11-24"
    assert ev["end_minutes"] > ev["start_minutes"]

    dl = fixtures_data.make_deadline(course="MAT-202")
    assert dl["course"] == "MAT-202"

    course = fixtures_data.make_course(code="CSC-305")
    assert course["code"] == "CSC-305"

    inbox = fixtures_data.make_inbox_item(status="saved")
    assert inbox["status"] == "saved"

    contest = fixtures_data.make_contest(platform_id="atcoder")
    assert contest["platform_id"] == "atcoder"

    project = fixtures_data.make_project("http://127.0.0.1:4321", is_pinned=True)
    assert project["url"] == "http://127.0.0.1:4321/ok"
    assert project["health_url"] == "http://127.0.0.1:4321/ok"
    assert project["tech_stack"] == ["fastapi", "react"]
    assert project["display_order"] == 1
    assert project["is_pinned"] is True

    puzzle = fixtures_data.make_puzzle(difficulty="hard")
    assert puzzle["difficulty"] == "hard"

    timer = fixtures_data.make_timer_session(duration_ms=900000)
    assert timer["duration_ms"] == 900000
    assert timer["mode"] == "focus"

    study = fixtures_data.make_class_study_session(course_code="CSC-203")
    assert study["mode"] == "class_study"
    assert study["course_code"] == "CSC-203"
    assert study["ritual_category"] == "course"


def test_headless_browser_and_dom_assertions_smoke(browser: object) -> None:
    """Exercise Playwright Chromium / Chrome fallback + DOM/CSS assertion helpers."""
    context = browser.new_context(viewport={"width": 1440, "height": 900})  # type: ignore[attr-defined]
    pg = context.new_page()
    try:
        html = """<!doctype html>
        <html>
        <head>
          <style>
            * { box-sizing: border-box; margin: 0; padding: 0; }
            body {
              --section-color: #9d4edd;
              background-color: #0b0c0e;
              background-image: radial-gradient(ellipse 90% 50% at 50% -10%, rgba(157, 78, 221, 0.16), transparent 75%);
              color: #e7e9ee;
              font-family: monospace;
            }
            #root > div { background: transparent; min-height: 100vh; padding: 24px; }
            .clock-layout {
              display: flex;
              gap: 20px;
              width: 1200px;
            }
            .clock-primary {
              width: 790px;
              background: #111214;
              padding: 16px;
            }
            .clock-history {
              width: 390px;
              background: #111214;
              padding: 16px;
            }
            .presets { height: 32px; margin-bottom: 12px; }
            .timer-display { font-weight: 800; font-size: 52px; line-height: 1.1; margin-bottom: 12px; }
            .controls { height: 36px; }
            .modal-backdrop {
              position: fixed;
              inset: 0;
              background: rgba(11, 12, 14, 0.85);
              display: flex;
              align-items: center;
              justify-content: center;
            }
            .modal-frame {
              width: 420px;
              padding: 20px;
              background: #111214;
              border: 1px solid #23262b;
            }
          </style>
        </head>
        <body data-section="arena">
          <div id="root">
            <div>
              <section class="clock-layout">
                <div class="clock-primary">
                  <div class="presets">15m 25m 50m</div>
                  <div class="timer-display">25:00</div>
                  <div class="controls">Start Reset Lap</div>
                </div>
                <aside class="clock-history">Day | Week | Month</aside>
              </section>
              <div class="modal-backdrop">
                <div class="modal-frame">Shortcuts Help</div>
              </div>
            </div>
          </div>
        </body>
        </html>"""
        pg.set_content(html)

        assertions.assert_section_theme(pg, "arena", expect_radial=True)
        assertions.assert_modal_contrast(pg, ".modal-frame", ".modal-backdrop")
        assertions.assert_clock_two_thirds_layout(
            pg,
            ".clock-layout",
            ".clock-primary",
            ".clock-history",
            presets_sel=".presets",
            controls_sel=".controls",
            numerals_sel=".timer-display",
        )
        assertions.assert_no_xss(pg)
        assertions.assert_no_horizontal_overflow(pg)

        # Negative verification: opaque #root container must fail assert_section_theme
        pg.evaluate("document.querySelector('#root').style.background = '#0b0c0e'")
        with pytest.raises(AssertionError):
            assertions.assert_section_theme(pg, "arena", expect_radial=True)
        pg.evaluate("document.querySelector('#root').style.background = 'transparent'")

        # Negative verification: transparent modal frame must fail contrast check
        pg.evaluate(
            "document.querySelector('.modal-frame').style.background = 'rgba(17, 18, 20, 0.5)'"
        )
        with pytest.raises(AssertionError):
            assertions.assert_modal_contrast(pg, ".modal-frame", ".modal-backdrop")

        # Negative verification: XSS global must fail assert_no_xss
        pg.evaluate("window.__xss = 1")
        with pytest.raises(AssertionError):
            assertions.assert_no_xss(pg)

        # Negative verification: wide element must fail assert_no_horizontal_overflow
        pg.evaluate(
            "document.querySelector('.clock-layout').style.width = '2400px'"
        )
        with pytest.raises(AssertionError):
            assertions.assert_no_horizontal_overflow(pg)
    finally:
        context.close()


def test_truncate_test_db_safe_under_active_main_event_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify _truncate_test_db runs on a worker thread even when a main loop is active."""
    import asyncio
    import threading
    from v2.tests.e2e import conftest as e2e_conftest

    seen_threads: list[int] = []
    main_thread_id = threading.get_ident()

    async def _fake_truncate(db_url: str) -> None:
        assert db_url.endswith("/omnidash_test")
        seen_threads.append(threading.get_ident())

    monkeypatch.setattr(e2e_conftest, "_truncate_test_db_async", _fake_truncate)

    async def _run_inside_active_loop() -> None:
        e2e_conftest._truncate_test_db(DEFAULT_E2E_DB_URL)

    try:
        asyncio.get_running_loop()
        loop_already_running = True
    except RuntimeError:
        loop_already_running = False

    if loop_already_running:
        e2e_conftest._truncate_test_db(DEFAULT_E2E_DB_URL)
    else:
        asyncio.run(_run_inside_active_loop())

    assert len(seen_threads) == 1
    assert seen_threads[0] != main_thread_id
