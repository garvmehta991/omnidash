"""Deterministic stdlib binary generators and API seed factories for OmniDash v2 E2E."""

from __future__ import annotations

import csv
import datetime
import io
import json
import math
import struct
import wave
import zipfile
import zlib
from typing import Any


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    length = struct.pack(">I", len(data))
    crc = struct.pack(">I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
    return length + chunk_type + data + crc


def make_png_bytes(
    width: int = 4,
    height: int = 4,
    rgba: tuple[int, int, int, int] = (0, 255, 136, 255),
) -> bytes:
    """Generate a valid RGBA PNG image deterministically using stdlib zlib."""
    if width <= 0 or height <= 0:
        raise ValueError("PNG width and height must be positive.")
    signature = b"\x89PNG\r\n\x1a\n"
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    pixel = bytes(max(0, min(255, c)) for c in rgba)
    raw_scanline = b"\x00" + pixel * width
    raw_image = raw_scanline * height
    compressed = zlib.compress(raw_image, level=6)
    return (
        signature
        + _png_chunk(b"IHDR", ihdr_data)
        + _png_chunk(b"IDAT", compressed)
        + _png_chunk(b"IEND", b"")
    )


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf_bytes(pages: list[str] | None = None) -> bytes:
    """Generate a valid multi-page PDF 1.4 document with accurate byte-offset xref."""
    page_texts = (
        list(pages)
        if pages is not None
        else [
            "OmniDash E2E Page 1: Eigenvalue",
            "OmniDash E2E Page 2: Shor",
        ]
    )
    if not page_texts:
        raise ValueError("PDF must contain at least one page.")

    objects: dict[int, bytes] = {}
    page_obj_ids = [4 + 2 * i for i in range(len(page_texts))]
    kids_ref = " ".join(f"{pid} 0 R" for pid in page_obj_ids)

    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[2] = f"<< /Type /Pages /Kids [{kids_ref}] /Count {len(page_texts)} >>".encode(
        "ascii"
    )
    objects[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"

    for i, text in enumerate(page_texts):
        page_id = 4 + 2 * i
        stream_id = 5 + 2 * i
        escaped = _escape_pdf_text(text)
        stream_bytes = f"BT /F1 16 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {stream_id} 0 R >>"
        ).encode("ascii")
        objects[stream_id] = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: dict[int, int] = {}
    total_objs = max(objects.keys())

    for obj_id in range(1, total_objs + 1):
        offsets[obj_id] = len(out)
        out.extend(f"{obj_id} 0 obj\n".encode("ascii"))
        out.extend(objects[obj_id])
        out.extend(b"\nendobj\n")

    xref_offset = len(out)
    out.extend(f"xref\n0 {total_objs + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for obj_id in range(1, total_objs + 1):
        out.extend(f"{offsets[obj_id]:010d} 00000 n \n".encode("ascii"))

    out.extend(
        (
            f"trailer\n<< /Size {total_objs + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(out)


def make_wav_bytes(duration_sec: float = 0.25, sample_rate: int = 8000) -> bytes:
    """Generate a valid 16-bit mono PCM RIFF WAV file via stdlib wave."""
    if duration_sec <= 0 or sample_rate <= 0:
        raise ValueError("duration_sec and sample_rate must be positive.")
    num_frames = max(1, int(duration_sec * sample_rate))
    freq_hz = 440.0
    amplitude = 8000

    pcm_frames = bytearray()
    for n in range(num_frames):
        sample = int(amplitude * math.sin(2.0 * math.pi * freq_hz * n / sample_rate))
        pcm_frames.extend(struct.pack("<h", sample))

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(pcm_frames))
    return buf.getvalue()


def make_csv_bytes(
    headers: list[str] | None = None,
    rows: list[list[str]] | None = None,
) -> bytes:
    """Generate deterministic UTF-8 CSV bytes."""
    hdr = headers if headers is not None else ["Course", "Score", "Grade"]
    data = (
        rows
        if rows is not None
        else [
            ["CSC-201", "95", "A+"],
            ["CSC-203", "91", "A"],
            ["MAT-202", "88", "B+"],
        ]
    )
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(hdr)
    writer.writerows(data)
    return buf.getvalue().encode("utf-8")


def make_json_bytes(obj: dict[str, Any] | list[Any] | None = None) -> bytes:
    """Generate deterministic UTF-8 formatted JSON bytes."""
    payload = (
        obj
        if obj is not None
        else {
            "service": "omnidash-v2",
            "version": 2,
            "modules": ["dashboard", "profile", "arena", "vault"],
        }
    )
    return (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")


def make_markdown_katex_bytes(
    title: str = "Shor Quantum Algorithm",
    keyword: str = "eigenvalue",
) -> bytes:
    """Generate Markdown containing inline/block KaTeX, fenced code, and a search keyword."""
    md = (
        f"# {title}\n\n"
        f"Phase estimation recovers the {keyword} phase $\\theta$ via $E = mc^2$.\n\n"
        "$$\n"
        "\\int_0^1 x^2\\,dx = \\frac{1}{3}\n"
        "$$\n\n"
        "```python\n"
        "def order_finding(a: int, n: int) -> int:\n"
        "    return pow(a, 2, n)\n"
        "```\n"
    )
    return md.encode("utf-8")


def make_xss_payloads() -> dict[str, str]:
    """Return deterministic XSS test vectors targeting window.__xss markers."""
    return {
        "img_onerror": '<img src=x onerror="window.__xss=1">',
        "script_tag": "<script>window.__xss2=2</script>",
        "svg_onload": '<svg xmlns="http://www.w3.org/2000/svg" onload="window.__xss3=3"></svg>',
        "href_js": '<a href="javascript:window.__xss4=4">click</a>',
        "markdown_xss": '# Safe Heading\n\n<img src=x onerror="window.__xss=1">\n<script>window.__xss2=2</script>',
        "html_xss": '<h2>Summary</h2><script>window.__xss2=2</script><img src=x onerror="window.__xss=1">',
    }


def make_valid_zip_bytes(files: dict[str, bytes] | None = None) -> bytes:
    """Generate a safe relative-path ZIP archive using stdlib zipfile."""
    entries = (
        files
        if files is not None
        else {
            "Notes/Week1/lec1.md": make_markdown_katex_bytes(),
            "Notes/Week1/sub/ex.py": b"print('omnidash e2e')\n",
            "Notes/readme.txt": b"OmniDash E2E Vault Archive\n",
        }
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel_path in sorted(entries.keys()):
            zf.writestr(rel_path, entries[rel_path])
    return buf.getvalue()


def make_zip_slip_bytes(
    evil_entry: str = "../../evil.txt",
    payload: bytes = b"pwned",
) -> bytes:
    """Generate an adversarial ZIP archive containing a path-traversal member."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        info = zipfile.ZipInfo(filename=evil_entry, date_time=(2026, 11, 26, 12, 0, 0))
        zf.writestr(info, payload)
    return buf.getvalue()


def _current_monday_iso() -> str:
    today = datetime.date(2026, 11, 23)
    return today.isoformat()


def _current_tuesday_iso() -> str:
    monday = datetime.date.fromisoformat(_current_monday_iso())
    return (monday + datetime.timedelta(days=1)).isoformat()


def _future_ist_iso(days: int = 2) -> str:
    dt = datetime.datetime(2026, 11, 26, 18, 0, 0) + datetime.timedelta(days=days)
    return dt.strftime("%Y-%m-%dT%H:%M:%S+05:30")


def make_timetable_event(**overrides: Any) -> dict[str, Any]:
    """Build a Dashboard weekly timetable event payload aligned with TimetableEvent."""
    data: dict[str, Any] = {
        "title": "Algorithms Lecture",
        "course_code": "CSC-203",
        "category": "lecture",
        "color": "#00ff88",
        "day_of_week": 1,  # 0=Monday .. 6=Sunday (Tuesday)
        "event_date": _current_tuesday_iso(),
        "start_minutes": 840,
        "end_minutes": 930,
        "is_recurring": False,
        "recurrence_rule": None,
        "location": "APJ AKB-407",
        "instructor": "Prof. Sharma",
        "notes": "E2E test timetable slot",
    }
    data.update(overrides)
    return data


def make_deadline(**overrides: Any) -> dict[str, Any]:
    """Build an academic deadline payload aligned with /api/v2/deadlines."""
    data: dict[str, Any] = {
        "title": "Lab 4 Submission",
        "course": "CSC-203",
        "due_date": _future_ist_iso(2),
        "type": "assignment",
        "completed": False,
    }
    data.update(overrides)
    return data


def make_course(**overrides: Any) -> dict[str, Any]:
    """Build a course payload aligned with /api/v2/courses."""
    data: dict[str, Any] = {
        "code": "CSC-201",
        "name": "Computer Organization & Architecture",
        "url": "https://iitr.ac.in/csc201",
    }
    data.update(overrides)
    return data


def make_inbox_item(**overrides: Any) -> dict[str, Any]:
    """Build an Inbox triage item aligned with /api/v2/inbox."""
    data: dict[str, Any] = {
        "id": "inbox-e2e-001",
        "msg_id": "<e2e-msg-001@iitr.ac.in>",
        "subject": "CSC-203 Midterm Schedule",
        "sender": "prof@iitr.ac.in",
        "snippet": "Midterm exam scheduled at 10:00 AM in LH-1.",
        "body": "Midterm exam scheduled at 10:00 AM in LH-1.",
        "html_body": "<p><b>Midterm Exam</b> scheduled at 10:00 AM in LH-1.</p>",
        "attachments": [],
        "guessed_date": _future_ist_iso(3),
        "course": "CSC-203",
        "category": "exam",
        "confidence": "high",
        "status": "pending",
    }
    data.update(overrides)
    return data


def make_contest(**overrides: Any) -> dict[str, Any]:
    """Build a contest entry aligned with /api/v2/contests."""
    start_epoch = 1795700000
    data: dict[str, Any] = {
        "platform": "Codeforces",
        "platform_id": "codeforces",
        "name": "Codeforces Round 999 (Div. 2)",
        "start_epoch": start_epoch,
        "start_time_ist": _future_ist_iso(1),
        "duration_seconds": 7200,
        "duration_str": "2h",
        "url": "https://codeforces.com/contests",
        "is_ongoing": False,
    }
    data.update(overrides)
    return data


def make_project(base_url: str = "http://127.0.0.1:9999", **overrides: Any) -> dict[str, Any]:
    """Build a Profile Project payload aligned with Project DB model."""
    data: dict[str, Any] = {
        "name": "Local Probe Service",
        "description": "E2E monitored service",
        "url": f"{base_url}/ok",
        "health_url": f"{base_url}/ok",
        "category": "web",
        "tech_stack": ["fastapi", "react"],
        "display_order": 1,
        "is_pinned": False,
    }
    data.update(overrides)
    return data


def make_puzzle(**overrides: Any) -> dict[str, Any]:
    """Build a Quant Puzzle payload aligned with /api/v2/puzzles."""
    data: dict[str, Any] = {
        "source": "Jane Street",
        "category": "Conditional Probability",
        "difficulty": "medium",
        "title": "Fair Coin from Biased Coin",
        "question": "Compute $P(\\text{HT}) = p(1-p)$.",
        "solution": "By symmetry $P(\\text{HT}) = P(\\text{TH})$.",
        "hint": "Pair consecutive flips.",
    }
    data.update(overrides)
    return data


def make_timer_session(**overrides: Any) -> dict[str, Any]:
    """Build a Focus/Zen timer session payload aligned with /api/v2/timer/sessions."""
    data: dict[str, Any] = {
        "label": "Deep Work Sprint",
        "duration_ms": 1500000,
        "mode": "focus",
        "course_code": None,
        "ritual_category": None,
        "laps": [{"lap": 1, "elapsed_ms": 600000}],
    }
    data.update(overrides)
    return data


def make_class_study_session(
    course_code: str = "CSC-201",
    **overrides: Any,
) -> dict[str, Any]:
    """Build a Class Study timer session linked to course ritual and XP."""
    data: dict[str, Any] = {
        "label": f"{course_code} Lecture Review",
        "duration_ms": 1800000,
        "mode": "class_study",
        "course_code": course_code,
        "ritual_category": "course",
        "laps": [{"lap": 1, "elapsed_ms": 900000}],
    }
    data.update(overrides)
    return data
