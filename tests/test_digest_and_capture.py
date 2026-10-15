"""
Unit and Integration Tests for Weekly Digest & Phone Quick-Capture (Mission E3).
"""

import unittest
from unittest.mock import patch
from datetime import datetime

from backend.factory import create_app
from backend.core.timeutil import IST
from backend.services.digest import (
    compile_weekly_digest,
    format_digest_message,
    send_weekly_digest,
)
from backend.services.capture import (
    parse_and_capture,
    _extract_course,
    _parse_due_date_time,
)
from backend.services.db import (
    db_conn,
    db_add_quick_note,
    db_get_quick_notes,
)


class TestWeeklyDigest(unittest.TestCase):
    """Test weekly performance metrics compilation, XP calculation, and ntfy formatting."""

    def test_compile_weekly_digest_structure(self):
        digest = compile_weekly_digest()
        self.assertIn("period", digest)
        self.assertIn("xp", digest)
        self.assertIn("total", digest["xp"])
        self.assertIn("focus", digest)
        self.assertIn("minutes", digest["focus"])
        self.assertIn("ritual", digest)
        self.assertIn("streak", digest["ritual"])
        self.assertIn("codeforces", digest)
        self.assertIn("solves_count", digest["codeforces"])
        self.assertIn("upcoming", digest)
        self.assertIn("deadlines", digest["upcoming"])
        self.assertIn("contests", digest["upcoming"])
        self.assertIn("attendance", digest)

    def test_format_digest_message(self):
        digest = compile_weekly_digest()
        msg = format_digest_message(digest)
        self.assertIn("OmniDash Weekly Digest", msg)
        self.assertIn("XP Gained", msg)
        self.assertIn("Focus:", msg)
        self.assertIn("Ritual Streak:", msg)
        self.assertIn("Attendance:", msg)

    @patch("backend.services.digest.send_notification")
    def test_send_weekly_digest_dispatch(self, mock_send):
        mock_send.return_value = True

        # Non-sunday without force -> skipped
        now_ist = datetime.now(IST)
        if now_ist.weekday() != 6:
            res_skip = send_weekly_digest(force=False)
            self.assertEqual(res_skip["status"], "skipped")
            mock_send.assert_not_called()

        # With force=True -> sends immediately
        res_force = send_weekly_digest(force=True)
        self.assertEqual(res_force["status"], "success")
        self.assertTrue(res_force["sent"])
        mock_send.assert_called_once()
        _, kwargs = mock_send.call_args
        self.assertEqual(kwargs["category"], "digest")
        self.assertIn("weekly-digest", kwargs["dedupe_key"])


class TestPhoneQuickCapture(unittest.TestCase):
    """Test parsing heuristics for deadlines, notes, and attendance."""

    def setUp(self):
        with db_conn() as conn:
            conn.execute("DELETE FROM quick_notes WHERE content LIKE 'TEST%';")
            conn.execute("DELETE FROM deadlines WHERE title LIKE 'TEST%';")

    def tearDown(self):
        with db_conn() as conn:
            conn.execute("DELETE FROM quick_notes WHERE content LIKE 'TEST%';")
            conn.execute("DELETE FROM deadlines WHERE title LIKE 'TEST%';")

    def test_extract_course_and_date_helpers(self):
        courses = {"CST-107": {"name": "Crypto"}, "MSO-103": {"name": "Math"}}
        c_code, clean = _extract_course("Assignment 1 for CST-107", courses)
        self.assertEqual(c_code, "CST-107")
        self.assertNotIn("for CST-107", clean)

        due_dt, clean_title = _parse_due_date_time("Calculus HW due tomorrow 5pm")
        self.assertIsNotNone(due_dt)
        self.assertIn("17:00", due_dt)
        self.assertIn("Calculus HW", clean_title)

    def test_quick_capture_deadline_explicit_and_nlp(self):
        # 1. Explicit dl: prefix
        res1 = parse_and_capture("dl: TEST Midterm Paper due tomorrow 6pm for CST-107")
        self.assertEqual(res1["status"], "success")
        self.assertEqual(res1["type"], "deadline")
        self.assertEqual(res1["item"]["course"], "CST-107")
        self.assertIn("18:00", res1["item"]["due_date"])

        # 2. NLP deadline intent via 'due'
        res2 = parse_and_capture("TEST Physics Lab due Friday 23:59")
        self.assertEqual(res2["status"], "success")
        self.assertEqual(res2["type"], "deadline")
        self.assertIn("TEST Physics Lab", res2["item"]["title"])
        self.assertIn("23:59", res2["item"]["due_date"])

    def test_quick_capture_attendance(self):
        res = parse_and_capture("att: CST-107 attended")
        self.assertEqual(res["status"], "success")
        self.assertEqual(res["type"], "attendance")
        self.assertEqual(res["item"]["course_code"], "CST-107")
        self.assertEqual(res["item"]["status"], "attended")

    def test_quick_capture_note_fallback_and_explicit(self):
        # 1. Explicit note:
        res1 = parse_and_capture("note: TEST remember to buy scientific calculator")
        self.assertEqual(res1["status"], "success")
        self.assertEqual(res1["type"], "note")
        self.assertIn("calculator", res1["item"]["content"])

        # 2. General fallback note
        res2 = parse_and_capture("TEST pick up dry cleaning on the way home")
        self.assertEqual(res2["status"], "success")
        self.assertEqual(res2["type"], "note")

        # Verify persisted in SQLite
        notes = db_get_quick_notes()
        test_notes = [n for n in notes if n["content"].startswith("TEST")]
        self.assertGreaterEqual(len(test_notes), 2)

    def test_empty_payload_error(self):
        res = parse_and_capture("")
        self.assertEqual(res["status"], "error")


class TestDigestAndCaptureAPI(unittest.TestCase):
    """Test HTTP API endpoints for weekly digest and quick-capture."""

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()

    def setUp(self):
        with db_conn() as conn:
            conn.execute("DELETE FROM quick_notes WHERE content LIKE 'TEST%';")
            conn.execute("DELETE FROM deadlines WHERE title LIKE 'TEST%';")

    def tearDown(self):
        with db_conn() as conn:
            conn.execute("DELETE FROM quick_notes WHERE content LIKE 'TEST%';")
            conn.execute("DELETE FROM deadlines WHERE title LIKE 'TEST%';")

    def test_api_digest_summary_and_send(self):
        res = self.client.get("/api/digest/summary")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["status"], "success")
        self.assertIn("digest", data)

        with patch("backend.services.digest.send_notification") as mock_send:
            mock_send.return_value = True
            res_send = self.client.post("/api/digest/send?force=true")
            self.assertEqual(res_send.status_code, 200)
            self.assertEqual(res_send.get_json()["status"], "success")

    def test_api_quick_capture_json_and_get_query(self):
        # 1. POST JSON
        res_post = self.client.post("/api/quick-capture", json={
            "text": "dl: TEST Algorithms Problem Set due tomorrow 5pm"
        })
        self.assertEqual(res_post.status_code, 200)
        data_post = res_post.get_json()
        self.assertEqual(data_post["status"], "success")
        self.assertEqual(data_post["type"], "deadline")

        # 2. GET Query param (iOS Shortcut support)
        res_get = self.client.get("/api/quick-capture?text=note:+TEST+phone+shortcut+test")
        self.assertEqual(res_get.status_code, 200)
        data_get = res_get.get_json()
        self.assertEqual(data_get["status"], "success")
        self.assertEqual(data_get["type"], "note")

        # 3. Root endpoint /quick-capture
        res_root = self.client.post("/quick-capture", json={"text": "note: TEST root test"})
        self.assertEqual(res_root.status_code, 200)

        # 4. Empty payload error
        bad = self.client.post("/api/quick-capture", json={})
        self.assertEqual(bad.status_code, 400)

    def test_api_quick_notes_crud(self):
        note = db_add_quick_note("TEST Note for deletion")
        note_id = note["id"]

        res_list = self.client.get("/api/quick-notes")
        self.assertEqual(res_list.status_code, 200)
        notes = res_list.get_json()["notes"]
        self.assertTrue(any(n["id"] == note_id for n in notes))

        res_del = self.client.delete(f"/api/quick-notes/{note_id}")
        self.assertEqual(res_del.status_code, 200)
        self.assertEqual(res_del.get_json()["status"], "success")
