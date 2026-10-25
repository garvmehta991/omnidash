"""
Test Suite for RFC 5545 Calendar Feed (Mission E1).
Verifies .ics structure, VEVENT properties, VALARM reminders, stable UIDs,
token protection, and reference page integration.
"""

import unittest
from unittest.mock import patch
from backend.factory import create_app
from backend.core.config import settings
from backend.services.calendar import (
    generate_calendar_ics,
    _fold_line,
    _escape_text,
    _parse_due_date_to_utc,
)


class TestCalendarFeed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = create_app().test_client()

    def test_line_folding_and_escaping(self):
        """Verify RFC 5545 line folding at 75 octets and special character escaping."""
        # Escaping
        raw = "Line 1\nLine 2; with, commas & backslash \\"
        escaped = _escape_text(raw)
        self.assertEqual(escaped, "Line 1\\nLine 2\\; with\\, commas & backslash \\\\")

        # Line folding (max 75 octets)
        long_line = "DESCRIPTION:" + "A" * 120
        folded = _fold_line(long_line, max_bytes=75)
        lines = folded.split("\r\n")
        self.assertGreater(len(lines), 1)
        for i, line in enumerate(lines):
            self.assertLessEqual(len(line.encode("utf-8")), 75)
            if i > 0:
                self.assertTrue(line.startswith(" "))

        # Unfolding restores original line
        unfolded = folded.replace("\r\n ", "")
        self.assertEqual(unfolded, long_line)

    def test_parse_due_date_to_utc(self):
        """Verify due date parsing to UTC datetime with IST default."""
        # Standard IST ISO datetime
        dt1 = _parse_due_date_to_utc("2026-10-09T12:00")
        self.assertIsNotNone(dt1)
        self.assertEqual(dt1.strftime("%Y%m%dT%H%M%SZ"), "20261009T063000Z")

        # Date only (defaults to 23:59 IST)
        dt2 = _parse_due_date_to_utc("2026-10-09")
        self.assertIsNotNone(dt2)
        self.assertEqual(dt2.strftime("%Y%m%dT%H%M%SZ"), "20261009T182900Z")

        # Invalid returns None
        self.assertIsNone(_parse_due_date_to_utc(None))
        self.assertIsNone(_parse_due_date_to_utc("invalid-date-string"))

    def test_calendar_ics_structure_and_vevents(self):
        """Verify generated .ics string conforms to RFC 5545 and contains VEVENTs with VALARM."""
        sample_deadlines = [{
            "id": "dl-sample-123",
            "title": "Algorithms Exam",
            "course": "CSC-203",
            "due_date": "2026-11-20T14:00:00+05:30",
            "completed": False,
        }]
        with patch("backend.services.calendar.load_deadlines", return_value=sample_deadlines):
            ics = generate_calendar_ics()
            self.assertTrue(ics.startswith("BEGIN:VCALENDAR\r\n"))
            self.assertTrue(ics.endswith("END:VCALENDAR\r\n"))
            self.assertIn("VERSION:2.0", ics)
            self.assertIn("PRODID:-//OmniDash//", ics)
            self.assertIn("X-WR-CALNAME:OmniDash Schedule", ics)
            self.assertIn("X-WR-TIMEZONE:Asia/Kolkata", ics)

            # Check for VEVENT entries
            self.assertIn("BEGIN:VEVENT", ics)
            self.assertIn("END:VEVENT", ics)
            self.assertIn("DTSTAMP:", ics)
            self.assertIn("DTSTART:", ics)
            self.assertIn("DTEND:", ics)
            self.assertIn("UID:", ics)

            # Check VALARM reminders
            self.assertIn("BEGIN:VALARM", ics)
            self.assertIn("ACTION:DISPLAY", ics)
            self.assertIn("TRIGGER:-PT1H", ics)
            self.assertIn("END:VALARM", ics)

            # Confirm stable UIDs across two successive generations
            ics_second = generate_calendar_ics()
            import re
            uids_first = re.findall(r"UID:(.+)", ics)
            uids_second = re.findall(r"UID:(.+)", ics_second)
            self.assertEqual(uids_first, uids_second)
            self.assertGreater(len(uids_first), 0)

    def test_api_calendar_endpoint(self):
        """Verify GET /api/calendar.ics returns 200 with text/calendar content type."""
        resp = self.client.get("/api/calendar.ics")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/calendar", resp.headers["Content-Type"])
        self.assertIn('inline; filename="omnidash_calendar.ics"', resp.headers.get("Content-Disposition", ""))
        self.assertIn("BEGIN:VCALENDAR", resp.data.decode("utf-8"))

        # Verify /api/v1/calendar.ics
        resp_v1 = self.client.get("/api/v1/calendar.ics")
        self.assertEqual(resp_v1.status_code, 200)

        # Verify root /calendar.ics
        resp_root = self.client.get("/calendar.ics")
        self.assertEqual(resp_root.status_code, 200)

    def test_calendar_token_protection(self):
        """Verify optional token protection when CALENDAR_FEED_TOKEN is set."""
        with patch.object(settings, "CALENDAR_FEED_TOKEN", "secure-feed-token-42"):
            # Missing token -> 401
            resp_no_token = self.client.get("/api/calendar.ics")
            self.assertEqual(resp_no_token.status_code, 401)
            self.assertIn("Unauthorized", resp_no_token.get_json()["message"])

            # Wrong token -> 401
            resp_wrong_token = self.client.get("/api/calendar.ics?token=wrong-token")
            self.assertEqual(resp_wrong_token.status_code, 401)

            # Valid token -> 200
            resp_valid = self.client.get("/api/calendar.ics?token=secure-feed-token-42")
            self.assertEqual(resp_valid.status_code, 200)
            self.assertIn("BEGIN:VCALENDAR", resp_valid.data.decode("utf-8"))

    def test_reference_page_calendar_sync_ui(self):
        """Verify reference page contains calendar subscription jump button and section."""
        resp = self.client.get("/reference")
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode("utf-8")
        self.assertIn('href="#calendar-sync"', html)
        self.assertIn('id="calendar-sync"', html)
        self.assertIn('id="cal-feed-url"', html)
        self.assertIn('id="cal-copy-btn"', html)
        self.assertIn('id="cal-webcal-btn"', html)
        self.assertIn("Phone Calendar Feed &amp; Sync", html)
