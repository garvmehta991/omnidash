"""
Unit and integration tests for Course Attendance Tracker (Mission E2).
"""
import unittest
from unittest.mock import patch

from backend.factory import create_app
from backend.services.attendance import (
    calculate_attendance_stats,
    get_attendance_summary,
)
from backend.services.db import (
    db_conn,
    db_log_attendance,
    db_toggle_attendance,
    db_delete_attendance,
    db_get_attendance_records,
    db_update_course_baseline,
)


class TestAttendanceCalculations(unittest.TestCase):
    """Test attendance percentage, can_miss, and must_attend calculations."""

    def test_zero_classes_defaults(self):
        stats = calculate_attendance_stats(0, 0)
        self.assertEqual(stats["attended"], 0)
        self.assertEqual(stats["missed"], 0)
        self.assertEqual(stats["total"], 0)
        self.assertEqual(stats["percentage"], 100.0)
        self.assertEqual(stats["can_miss"], 0)
        self.assertEqual(stats["must_attend"], 0)
        self.assertEqual(stats["status"], "safe")

    def test_safe_attendance_high_margin(self):
        # 18 attended, 2 missed -> 90% (total 20).
        # can_miss = int(18 / 0.75) - 20 = 24 - 20 = 4.
        stats = calculate_attendance_stats(18, 2)
        self.assertEqual(stats["percentage"], 90.0)
        self.assertEqual(stats["can_miss"], 4)
        self.assertEqual(stats["must_attend"], 0)
        self.assertEqual(stats["status"], "safe")

    def test_warning_near_cutoff(self):
        # 8 attended, 2 missed -> 80% (total 10).
        # can_miss = int(8 / 0.75) - 10 = 10 - 10 = 0.
        # Since can_miss <= 1, status is 'warning'.
        stats = calculate_attendance_stats(8, 2)
        self.assertEqual(stats["percentage"], 80.0)
        self.assertEqual(stats["can_miss"], 0)
        self.assertEqual(stats["must_attend"], 0)
        self.assertEqual(stats["status"], "warning")

    def test_warning_percentage_under_78(self):
        # 77 attended, 23 missed -> 77.0% (total 100).
        # can_miss = int(77 / 0.75) - 100 = 102 - 100 = 2.
        # Since percentage <= 78.0, status is 'warning'.
        stats = calculate_attendance_stats(77, 23)
        self.assertEqual(stats["percentage"], 77.0)
        self.assertEqual(stats["status"], "warning")

    def test_critical_under_cutoff(self):
        # 7 attended, 3 missed -> 70% (total 10).
        # Below 75% -> must_attend needed to reach >= 75%:
        # Need (7 + x) / (10 + x) >= 0.75 => 7 + x >= 7.5 + 0.75x => 0.25x >= 0.5 => x >= 2.
        stats = calculate_attendance_stats(7, 3)
        self.assertEqual(stats["percentage"], 70.0)
        self.assertEqual(stats["can_miss"], 0)
        self.assertEqual(stats["must_attend"], 2)
        self.assertEqual(stats["status"], "critical")


class TestAttendanceDatabaseAndService(unittest.TestCase):
    """Test SQLite attendance persistence, toggle, and summary."""

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app_context = cls.app.app_context()
        cls.app_context.push()

    @classmethod
    def tearDownClass(cls):
        cls.app_context.pop()

    def setUp(self):
        with db_conn() as conn:
            conn.execute("DELETE FROM course_attendance WHERE course_code LIKE 'TEST%';")
            conn.execute("DELETE FROM courses WHERE code LIKE 'TEST%';")

    def tearDown(self):
        with db_conn() as conn:
            conn.execute("DELETE FROM course_attendance WHERE course_code LIKE 'TEST%';")
            conn.execute("DELETE FROM courses WHERE code LIKE 'TEST%';")

    def test_log_and_delete_attendance(self):
        rec = db_log_attendance("TEST-CS101", "2026-10-15", "slot-1", "attended", "Lab 1")
        self.assertIsNotNone(rec)
        rec_id = rec["id"]

        records = db_get_attendance_records("TEST-CS101")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["status"], "attended")
        self.assertEqual(records[0]["notes"], "Lab 1")

        # Deleting record
        self.assertTrue(db_delete_attendance(record_id=rec_id))
        self.assertEqual(len(db_get_attendance_records("TEST-CS101")), 0)

    def test_toggle_attendance_cycle(self):
        # 1st toggle: absent/none -> attended
        res1 = db_toggle_attendance("TEST-CS102", "2026-10-15", "slot-2")
        self.assertEqual(res1["status"], "attended")

        # 2nd toggle: attended -> missed
        res2 = db_toggle_attendance("TEST-CS102", "2026-10-15", "slot-2")
        self.assertEqual(res2["status"], "missed")

        # 3rd toggle: missed -> deleted
        res3 = db_toggle_attendance("TEST-CS102", "2026-10-15", "slot-2")
        self.assertTrue(res3.get("deleted"))
        self.assertEqual(res3.get("status"), "unlogged")

        records = db_get_attendance_records("TEST-CS102")
        self.assertEqual(len(records), 0)

    def test_baseline_and_summary_aggregation(self):
        # Insert test course with baseline
        with db_conn() as conn:
            conn.execute(
                "INSERT INTO courses (code, name, url, base_attended, base_missed) VALUES (?, ?, ?, ?, ?);",
                ("TEST-MATH", "Advanced Math", "https://example.com", 15, 5),
            )

        # Baseline: 15 attended, 5 missed = 75%
        summary = get_attendance_summary()
        self.assertIn("TEST-MATH", summary["courses"])
        c_stat = summary["courses"]["TEST-MATH"]
        self.assertEqual(c_stat["attended"], 15)
        self.assertEqual(c_stat["missed"], 5)
        self.assertEqual(c_stat["total"], 20)
        self.assertEqual(c_stat["percentage"], 75.0)
        self.assertEqual(c_stat["status"], "warning")

        # Log 1 attended class -> 16 attended, 5 missed = 16/21 = 76.2%
        db_log_attendance("TEST-MATH", "2026-10-15", "slot-math", "attended")
        summary2 = get_attendance_summary()
        self.assertEqual(summary2["courses"]["TEST-MATH"]["attended"], 16)
        self.assertEqual(summary2["courses"]["TEST-MATH"]["total"], 21)

        # Update baseline
        db_update_course_baseline("TEST-MATH", 20, 2)
        summary3 = get_attendance_summary()
        # 20 base + 1 logged = 21 attended; 2 base + 0 logged = 2 missed
        self.assertEqual(summary3["courses"]["TEST-MATH"]["attended"], 21)
        self.assertEqual(summary3["courses"]["TEST-MATH"]["missed"], 2)


class TestAttendanceAPIAndAlerts(unittest.TestCase):
    """Test attendance HTTP API and ntfy alert hooks."""

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()

    def setUp(self):
        with db_conn() as conn:
            conn.execute("DELETE FROM course_attendance WHERE course_code LIKE 'TEST%';")
            conn.execute("DELETE FROM courses WHERE code LIKE 'TEST%';")

    def tearDown(self):
        with db_conn() as conn:
            conn.execute("DELETE FROM course_attendance WHERE course_code LIKE 'TEST%';")
            conn.execute("DELETE FROM courses WHERE code LIKE 'TEST%';")

    def test_api_summary_and_records(self):
        res = self.client.get("/api/attendance/summary")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["status"], "success")
        self.assertIn("summary", data)

        res_rec = self.client.get("/api/attendance/records")
        self.assertEqual(res_rec.status_code, 200)
        self.assertEqual(res_rec.get_json()["status"], "success")

    def test_api_log_and_toggle(self):
        # 1. Log attendance
        res_log = self.client.post("/api/attendance/log", json={
            "course_code": "TEST-PHY",
            "date": "2026-10-15",
            "slot_id": "phy-1",
            "status": "attended",
            "notes": "Chapter 1",
        })
        self.assertEqual(res_log.status_code, 200)
        log_data = res_log.get_json()
        self.assertEqual(log_data["status"], "success")
        self.assertEqual(log_data["record"]["status"], "attended")

        # 2. Toggle attendance
        res_toggle = self.client.post("/api/attendance/toggle", json={
            "course_code": "TEST-PHY",
            "slot_id": "phy-1",
        })
        self.assertEqual(res_toggle.status_code, 200)
        toggle_data = res_toggle.get_json()
        self.assertEqual(toggle_data["status"], "success")
        # should now be 'missed'
        self.assertEqual(toggle_data["record"]["status"], "missed")

        # 3. Bad request with missing course_code
        bad_req = self.client.post("/api/attendance/log", json={"status": "attended"})
        self.assertEqual(bad_req.status_code, 400)

        # 4. Bad request with invalid status
        bad_status = self.client.post("/api/attendance/log", json={
            "course_code": "TEST-PHY",
            "status": "invalid_status",
        })
        self.assertEqual(bad_status.status_code, 400)

    def test_api_baseline_and_delete(self):
        with db_conn() as conn:
            conn.execute(
                "INSERT INTO courses (code, name, url, base_attended, base_missed) VALUES (?, ?, ?, ?, ?);",
                ("TEST-CHEM", "Chemistry", "https://example.com", 0, 0),
            )

        res_base = self.client.post("/api/attendance/baseline", json={
            "course_code": "TEST-CHEM",
            "base_attended": 12,
            "base_missed": 3,
        })
        self.assertEqual(res_base.status_code, 200)
        self.assertEqual(res_base.get_json()["status"], "success")

        # Log a record and delete it via API
        rec_id = db_log_attendance("TEST-CHEM", "2026-10-15", "c-1", "attended")
        res_del = self.client.delete("/api/attendance", json={"record_id": rec_id})
        self.assertEqual(res_del.status_code, 200)
        self.assertEqual(res_del.get_json()["status"], "success")

    @patch("backend.services.attendance.send_notification")
    def test_attendance_alerts_ntfy(self, mock_send_warning):
        mock_send_warning.return_value = True

        with db_conn() as conn:
            conn.execute(
                "INSERT INTO courses (code, name, url, base_attended, base_missed) VALUES (?, ?, ?, ?, ?);",
                ("TEST-WARN", "Warning Course", "https://example.com", 7, 3),
            )

        res = self.client.post("/api/attendance/check-alerts")
        self.assertEqual(res.status_code, 200)
        mock_send_warning.assert_called()

    def test_page_templates_render_attendance_elements(self):
        # Index dashboard page
        res_home = self.client.get("/")
        self.assertEqual(res_home.status_code, 200)
        html_home = res_home.get_data(as_text=True)
        self.assertIn("attendanceModal", html_home)
        self.assertIn("attendancePillsRow", html_home)
        self.assertIn("attendanceSummaryData", html_home)

        # Profile page
        res_prof = self.client.get("/profile")
        self.assertEqual(res_prof.status_code, 200)
        html_prof = res_prof.get_data(as_text=True)
        self.assertIn("Course Attendance Tracker", html_prof)
        self.assertIn("quickLogAttendance", html_prof)
