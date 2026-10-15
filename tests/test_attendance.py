"""
Tests verifying removal of Course Attendance Tracker (Phase 1.1).
"""
import unittest

from backend.factory import create_app
from backend.services.capture import parse_and_capture


class TestAttendanceRemoval(unittest.TestCase):
    """Test attendance route 404s, markup absence, and capture routing."""

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()

    def test_attendance_api_routes_return_404(self):
        routes_and_methods = [
            ("/api/attendance/summary", "get"),
            ("/api/attendance/records", "get"),
            ("/api/attendance/log", "post"),
            ("/api/attendance/toggle", "post"),
            ("/api/attendance/baseline", "post"),
            ("/api/attendance/check-alerts", "post"),
        ]
        for route, method in routes_and_methods:
            if method == "get":
                res = self.client.get(route)
            else:
                res = self.client.post(route, json={})
            self.assertEqual(res.status_code, 404, f"Route {route} should return 404")

    def test_templates_do_not_render_attendance_elements(self):
        # Index dashboard page
        res_home = self.client.get("/")
        self.assertEqual(res_home.status_code, 200)
        html_home = res_home.get_data(as_text=True)
        self.assertNotIn("attendanceModal", html_home)
        self.assertNotIn("attendancePillsRow", html_home)
        self.assertNotIn("attendanceSummaryData", html_home)

        # Profile page
        res_prof = self.client.get("/profile")
        self.assertEqual(res_prof.status_code, 200)
        html_prof = res_prof.get_data(as_text=True)
        self.assertNotIn("Course Attendance Tracker", html_prof)
        self.assertNotIn("quickLogAttendance", html_prof)

    def test_quick_capture_att_prefix_falls_back_to_note(self):
        res = parse_and_capture("att: CST-107 attended")
        self.assertEqual(res["status"], "success")
        self.assertEqual(res["type"], "note")
        self.assertIn("CST-107", res["item"]["content"])
