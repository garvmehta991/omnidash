"""Opaque-box CSS, DOM, layout, and security assertion helpers for OmniDash v2 E2E."""

from __future__ import annotations

import re
import urllib.parse
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Page

DEFAULT_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

SECTION_EXPECTED_RGB: dict[str, set[tuple[int, int, int]]] = {
    "dashboard": {(0, 255, 136)},
    "profile": {(110, 168, 254)},
    "analytics": {(110, 168, 254)},
    "arena": {(157, 78, 221)},
    "vault": {(234, 179, 8)},
    "drive": {(234, 179, 8)},
    "reference": {(88, 166, 255), (110, 168, 254)},
    "help": {(88, 166, 255), (110, 168, 254)},
}

_NUM_TOKEN = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?%?"

_RGB_COMMA_RE = re.compile(
    rf"^rgba?\(\s*({_NUM_TOKEN})\s*,\s*({_NUM_TOKEN})\s*,\s*({_NUM_TOKEN})(?:\s*,\s*({_NUM_TOKEN}))?\s*\)$",
    re.IGNORECASE,
)
_RGB_SPACE_RE = re.compile(
    rf"^rgba?\(\s*({_NUM_TOKEN})\s+({_NUM_TOKEN})\s+({_NUM_TOKEN})(?:\s*/\s*({_NUM_TOKEN}))?\s*\)$",
    re.IGNORECASE,
)
_COLOR_SRGB_RE = re.compile(
    rf"^color\(\s*srgb\s+({_NUM_TOKEN})\s+({_NUM_TOKEN})\s+({_NUM_TOKEN})(?:\s*/\s*({_NUM_TOKEN}))?\s*\)$",
    re.IGNORECASE,
)
_HEX_COLOR_RE = re.compile(
    r"^#([0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})$",
    re.IGNORECASE,
)


def _parse_rgb_channel(token: str) -> int:
    if token.endswith("%"):
        pct = float(token[:-1])
        val = round(max(0.0, min(100.0, pct)) * 2.55)
    else:
        val = round(float(token))
    return max(0, min(255, val))


def _parse_srgb_channel(token: str) -> int:
    if token.endswith("%"):
        unit = float(token[:-1]) / 100.0
    else:
        unit = float(token)
    unit = max(0.0, min(1.0, unit))
    return max(0, min(255, round(unit * 255.0)))


def _parse_alpha(token: str | None) -> float:
    if token is None:
        return 1.0
    if token.endswith("%"):
        val = float(token[:-1]) / 100.0
    else:
        val = float(token)
    return max(0.0, min(1.0, val))


def parse_rgba(css_color: str) -> tuple[int, int, int, float]:
    """Parse a CSS color string into ``(r, g, b, alpha)``.

    Supports ``transparent``, ``rgb(...)``, ``rgba(...)``, CSS Color 4 space/slash
    syntax, ``color(srgb r g b [/ a])``, and ``#rgb`` / ``#rrggbb`` / ``#rrggbbaa``.
    """
    if not isinstance(css_color, str):
        raise ValueError(f"Expected string CSS color, got {type(css_color).__name__}")

    text = css_color.strip()
    if not text:
        raise ValueError(f"Unparseable CSS color: {css_color!r}")

    if text.lower() == "transparent":
        return (0, 0, 0, 0.0)

    hex_match = _HEX_COLOR_RE.match(text)
    if hex_match:
        h = hex_match.group(1)
        if len(h) == 3:
            r, g, b = (int(c * 2, 16) for c in h)
            return (r, g, b, 1.0)
        if len(h) == 4:
            r, g, b, a_byte = (int(c * 2, 16) for c in h)
            return (r, g, b, round(a_byte / 255.0, 4))
        if len(h) == 6:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0)
        return (
            int(h[0:2], 16),
            int(h[2:4], 16),
            int(h[4:6], 16),
            round(int(h[6:8], 16) / 255.0, 4),
        )

    for pattern in (_RGB_COMMA_RE, _RGB_SPACE_RE):
        m = pattern.match(text)
        if m:
            r = _parse_rgb_channel(m.group(1))
            g = _parse_rgb_channel(m.group(2))
            b = _parse_rgb_channel(m.group(3))
            a = _parse_alpha(m.group(4))
            return (r, g, b, a)

    srgb_match = _COLOR_SRGB_RE.match(text)
    if srgb_match:
        r = _parse_srgb_channel(srgb_match.group(1))
        g = _parse_srgb_channel(srgb_match.group(2))
        b = _parse_srgb_channel(srgb_match.group(3))
        a = _parse_alpha(srgb_match.group(4))
        return (r, g, b, a)

    raise ValueError(f"Unparseable CSS color: {css_color!r}")


def compute_two_thirds_ratios(
    container_width: float,
    clock_width: float,
    history_width: float,
) -> tuple[float, float]:
    """Validate and return ``(clock_ratio, history_ratio)`` for 2/3 + 1/3 clock layout."""
    assert container_width > 0, f"container_width must be > 0, got {container_width}"
    assert clock_width > 0, f"clock_width must be > 0, got {clock_width}"
    assert history_width > 0, f"history_width must be > 0, got {history_width}"

    r_clock = clock_width / container_width
    r_hist = history_width / container_width

    assert 0.58 <= r_clock <= 0.72, (
        f"Expected primary clock width ratio in [0.58, 0.72] (~2/3), "
        f"got {r_clock:.3f} ({clock_width}/{container_width})"
    )
    assert 0.28 <= r_hist <= 0.40, (
        f"Expected history panel width ratio in [0.28, 0.40] (~1/3), "
        f"got {r_hist:.3f} ({history_width}/{container_width})"
    )
    return (r_clock, r_hist)


def assert_modal_contrast(
    page: Page,
    frame_selector: str,
    backdrop_selector: str | None = None,
) -> None:
    """Assert modal frame is solid dark (alpha=1) and optional backdrop is translucent."""
    frame = page.locator(frame_selector).first
    assert frame.is_visible(), f"Modal frame {frame_selector!r} is not visible."

    frame_bg = frame.evaluate("el => getComputedStyle(el).backgroundColor")
    r, g, b, alpha = parse_rgba(frame_bg)
    assert alpha >= 0.999, (
        f"Modal frame {frame_selector!r} must have solid opaque background (alpha=1), "
        f"got {frame_bg!r} (alpha={alpha})"
    )
    assert max(r, g, b) <= 64, (
        f"Modal frame {frame_selector!r} must have dark background (RGB <= 64), "
        f"got {frame_bg!r}"
    )

    if backdrop_selector is not None:
        backdrop = page.locator(backdrop_selector).first
        assert backdrop.is_visible(), (
            f"Modal backdrop {backdrop_selector!r} is not visible."
        )
        backdrop_bg = backdrop.evaluate("el => getComputedStyle(el).backgroundColor")
        _, _, _, b_alpha = parse_rgba(backdrop_bg)
        assert 0.0 < b_alpha < 1.0, (
            f"Modal backdrop {backdrop_selector!r} must be translucent (0 < alpha < 1), "
            f"got {backdrop_bg!r} (alpha={b_alpha})"
        )


def assert_section_theme(
    page: Page,
    section: str,
    expect_radial: bool = True,
) -> None:
    """Assert ``body[data-section]``, ``--section-color``, and unobscured radial tint."""
    info = page.evaluate(
        """() => {
            const bodyStyle = getComputedStyle(document.body);
            const rootEl = document.querySelector('#root');
            const rootWrapper = document.querySelector('#root > div');
            return {
                dataSection: document.body.dataset.section || "",
                bgImage: bodyStyle.backgroundImage || "",
                sectionColor: bodyStyle.getPropertyValue('--section-color').trim(),
                rootBg: rootEl ? getComputedStyle(rootEl).backgroundColor : null,
                rootWrapperBg: rootWrapper ? getComputedStyle(rootWrapper).backgroundColor : null,
            };
        }"""
    )

    assert info["dataSection"] == section, (
        f"Expected body[data-section]={section!r}, got {info['dataSection']!r}"
    )
    assert info["sectionColor"], "Expected CSS variable --section-color to be non-empty."

    if section in SECTION_EXPECTED_RGB:
        r, g, b, _ = parse_rgba(info["sectionColor"])
        expected_set = SECTION_EXPECTED_RGB[section]
        assert (r, g, b) in expected_set, (
            f"Section {section!r} --section-color={info['sectionColor']!r} "
            f"resolved to {(r, g, b)}, expected one of {sorted(expected_set)}"
        )

    if expect_radial:
        assert "radial-gradient" in info["bgImage"], (
            f"Expected body backgroundImage to contain radial-gradient for {section!r}, "
            f"got {info['bgImage']!r}"
        )
        if info["rootBg"] is not None:
            _, _, _, root_alpha = parse_rgba(info["rootBg"])
            assert root_alpha == 0.0, (
                f"Expected #root container to be transparent (alpha=0) so radial "
                f"tint shows through, got {info['rootBg']!r}"
            )
        if info["rootWrapperBg"] is not None:
            _, _, _, wrapper_alpha = parse_rgba(info["rootWrapperBg"])
            assert wrapper_alpha == 0.0, (
                f"Expected #root > div wrapper to be transparent (alpha=0) so radial "
                f"tint shows through, got {info['rootWrapperBg']!r}"
            )


def assert_clock_two_thirds_layout(
    page: Page,
    container_sel: str,
    clock_sel: str,
    history_sel: str,
    *,
    presets_sel: str | None = None,
    controls_sel: str | None = None,
    numerals_sel: str | None = None,
) -> None:
    """Assert 2/3 primary clock + 1/3 history layout, bold numerals, and control order."""
    container = page.locator(container_sel).first
    clock = page.locator(clock_sel).first
    history = page.locator(history_sel).first

    assert container.is_visible(), f"Clock container {container_sel!r} not visible."
    assert clock.is_visible(), f"Clock panel {clock_sel!r} not visible."
    assert history.is_visible(), f"History panel {history_sel!r} not visible."

    c_box = container.bounding_box()
    clk_box = clock.bounding_box()
    h_box = history.bounding_box()
    assert c_box and clk_box and h_box, "Failed to measure bounding boxes for clock layout."

    compute_two_thirds_ratios(c_box["width"], clk_box["width"], h_box["width"])

    non_overlapping = (
        clk_box["x"] + clk_box["width"] <= h_box["x"] + 4.0
        or h_box["x"] + h_box["width"] <= clk_box["x"] + 4.0
    )
    assert non_overlapping, (
        f"Clock ({clk_box}) and history ({h_box}) panels overlap horizontally."
    )
    assert abs(clk_box["y"] - h_box["y"]) <= 32.0, (
        f"Clock (y={clk_box['y']}) and history (y={h_box['y']}) should be aligned side-by-side."
    )

    num_selector = (
        numerals_sel
        or f"{clock_sel} .timer-display, {clock_sel} [data-testid='clock-display']"
    )
    numerals = page.locator(num_selector).first
    assert numerals.is_visible(), f"Clock numerals {num_selector!r} not visible."

    num_style = numerals.evaluate(
        """el => {
            const st = getComputedStyle(el);
            return { fontWeight: st.fontWeight, fontSize: st.fontSize };
        }"""
    )
    raw_weight = str(num_style["fontWeight"]).strip().lower()
    if raw_weight == "bold":
        weight = 700.0
    elif raw_weight == "normal":
        weight = 400.0
    else:
        weight = float(raw_weight)
    assert weight >= 800.0, (
        f"Clock numerals must be heavy bold (fontWeight >= 800), got {num_style['fontWeight']!r}"
    )

    font_size = float(str(num_style["fontSize"]).replace("px", "").strip())
    assert font_size >= 36.0, (
        f"Clock numerals fontSize must be >= 36px, got {num_style['fontSize']!r}"
    )

    num_box = numerals.bounding_box()
    assert num_box is not None, "Clock numerals bounding box unavailable."

    if presets_sel is not None:
        presets = page.locator(presets_sel).first
        assert presets.is_visible(), f"Timer presets {presets_sel!r} not visible."
        p_box = presets.bounding_box()
        assert p_box is not None
        assert p_box["y"] + p_box["height"] <= num_box["y"] + 4.0, (
            f"Timer presets ({p_box}) must appear above clock numerals ({num_box})."
        )

    if controls_sel is not None:
        controls = page.locator(controls_sel).first
        assert controls.is_visible(), f"Timer controls {controls_sel!r} not visible."
        ctrl_box = controls.bounding_box()
        assert ctrl_box is not None
        assert ctrl_box["y"] >= num_box["y"] + num_box["height"] - 4.0, (
            f"Timer controls ({ctrl_box}) must appear below clock numerals ({num_box})."
        )


def assert_no_external_cdn_requests(
    urls: list[str],
    allowed_hosts: set[str] | None = None,
) -> None:
    """Assert that zero captured network URLs hit external hosts or CDNs."""
    allowed_source = DEFAULT_ALLOWED_HOSTS if allowed_hosts is None else allowed_hosts
    allowed = {h.lower() for h in allowed_source}
    violations: list[str] = []

    for url in urls:
        stripped = url.strip()
        if stripped.startswith("//"):
            violations.append(url)
            continue

        parsed = urllib.parse.urlparse(stripped)
        scheme = (parsed.scheme or "").lower()
        if scheme in {"data", "blob", "about"}:
            continue
        if scheme == "":
            if parsed.netloc:
                violations.append(url)
            continue
        if scheme in {"http", "https", "ws", "wss"}:
            host = (parsed.hostname or "").lower()
            if host not in allowed:
                violations.append(url)
            continue

        violations.append(url)

    assert not violations, (
        "External CDN/network requests detected:\n  " + "\n  ".join(violations)
    )


def assert_no_xss(page: Page) -> None:
    """Assert no injected XSS globals fired and no unexpected JS dialogs popped."""
    markers = page.evaluate(
        """() => ({
            xss: window.__xss ?? null,
            xss2: window.__xss2 ?? null,
            xss3: window.__xss3 ?? null,
            xss4: window.__xss4 ?? null,
        })"""
    )
    triggered = {k: v for k, v in markers.items() if v is not None}
    assert not triggered, f"XSS execution markers detected: {triggered!r}"

    dialogs = getattr(page, "dialogs", None)
    if dialogs:
        assert not dialogs, f"Unexpected browser dialog(s) triggered: {dialogs!r}"


def assert_no_horizontal_overflow(page: Page, tolerance_px: int = 1) -> None:
    """Assert the document does not overflow the viewport horizontally."""
    dims = page.evaluate(
        """() => ({
            scrollWidth: document.documentElement.scrollWidth,
            innerWidth: window.innerWidth,
        })"""
    )
    assert dims["scrollWidth"] <= dims["innerWidth"] + tolerance_px, (
        f"Horizontal overflow detected: scrollWidth={dims['scrollWidth']} > "
        f"innerWidth={dims['innerWidth']} (+{tolerance_px}px tolerance)"
    )
