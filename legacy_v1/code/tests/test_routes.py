from backend.core.config import settings
"""
Test suite for Kiosk Dashboard: Timetable validation, route testing, and contest integration.
"""

import unittest
from backend.models.timetable import DAYS, TIME_SLOTS, RAW_SCHEDULE, parse_cell, get_full_timetable


class TestTimetableData(unittest.TestCase):
    def test_slots_and_days(self):
        self.assertEqual(len(DAYS), 5)
        self.assertEqual(len(TIME_SLOTS), 10)
        self.assertEqual(len(RAW_SCHEDULE), 10)

    def test_cell_parsing_types(self):
        # Lecture
        l_cell = parse_cell("L MSO-103 Batch 1, Amit Upadhyay, GB-202")
        self.assertEqual(l_cell["type"], "L")
        self.assertEqual(l_cell["badge_color"], "lecture")
        self.assertEqual(l_cell["course"], "MSO-103")
        self.assertEqual(l_cell["room"], "GB-202")
        self.assertEqual(l_cell["instructor"], "")
        self.assertEqual(l_cell["batches"], "")

        # Tutorial
        t_cell = parse_cell("T MAB-103, 25CS2, Arbaz Khan, APJ AKB-404")
        self.assertEqual(t_cell["type"], "T")
        self.assertEqual(t_cell["badge_color"], "tutorial")
        self.assertEqual(t_cell["course"], "MAB-103")
        self.assertEqual(t_cell["room"], "APJ AKB-404")

        # Practical
        p_cell = parse_cell("P CST-107 Batch 1, Sugata Gangopadhyay")
        self.assertEqual(p_cell["type"], "P")
        self.assertEqual(p_cell["badge_color"], "practical")
        self.assertEqual(p_cell["course"], "CST-107")
        self.assertEqual(p_cell["instructor"], "")

        # Lunch
        lunch_cell = parse_cell("LUNCH")
        self.assertEqual(lunch_cell["type"], "LUNCH")
        self.assertEqual(lunch_cell["badge_color"], "lunch")

        # Empty
        empty_cell = parse_cell("—")
        self.assertEqual(empty_cell["type"], "EMPTY")
        self.assertEqual(empty_cell["badge_color"], "empty")

    def test_specific_schedule_entries(self):
        grid = get_full_timetable()
        self.assertEqual(len(grid), 10)

        # Slot time shows start time only
        self.assertEqual(grid[0]["slot"]["time"], "08:00")
        self.assertEqual(grid[3]["slot"]["time"], "11:05")

        # Tuesday 14:00-18:00 (slots 6, 7, 8, 9) all P CST-107
        for slot_idx in [6, 7, 8, 9]:
            tue_cell = grid[slot_idx]["cells"]["Tuesday"]
            self.assertEqual(tue_cell["type"], "P")
            self.assertEqual(tue_cell["course"], "CST-107")
            self.assertEqual(tue_cell["instructor"], "")

        # Friday 15:00-15:55 (slot 7) T CSC-203
        fri_cell = grid[7]["cells"]["Friday"]
        self.assertEqual(fri_cell["type"], "T")
        self.assertEqual(fri_cell["course"], "CSC-203")
        self.assertEqual(fri_cell["room"], "APJ AKB-406")

        # Lunch slot (slot 5, 13:00-14:00)
        self.assertTrue(grid[5]["slot"]["is_lunch"])
        for day in DAYS:
            self.assertEqual(grid[5]["cells"][day]["type"], "LUNCH")


class TestFlaskRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        from backend.factory import create_app
        from backend.core.config import settings
        from backend.services.db import db_load_timer_sessions
        cls.client = create_app().test_client()

        cls.config_file = settings.CONFIG_FILE
        cls.courses_file = settings.COURSES_FILE
        cls.deadlines_file = settings.DEADLINES_FILE
        cls.cf_cache_file = settings.CF_CACHE_FILE
        cls.timer_sessions_file = settings.TIMER_SESSIONS_FILE

        # Deep backup of user live data so testing never mutates user links/deadlines/cf stats/config/sessions
        from backend.services.db import db_load_courses, db_load_deadlines, db_save_deadlines
        from backend.services.config import load_courses
        cls.orig_timer_sessions = db_load_timer_sessions()
        cls.orig_courses = db_load_courses() or dict(load_courses())
        cls.orig_deadlines = db_load_deadlines(max_completed_age_days=None)

        # Ensure at least one active deadline exists during tests so event countdown and list invariants hold
        has_active = any(not d.get("completed", False) for d in (cls.orig_deadlines or []))
        if not has_active:
            sample_active = {
                "id": "dl-fixture-active-countdown",
                "title": "Semester Project Demo",
                "course": "CSC-201",
                "due_date": "2027-11-20T18:00",
                "completed": False,
                "completed_at": None,
            }
            db_save_deadlines(list(cls.orig_deadlines or []) + [sample_active])

        cls.orig_timer_sessions_json = None
        if os.path.exists(settings.TIMER_SESSIONS_FILE):
            with open(settings.TIMER_SESSIONS_FILE, "r", encoding="utf-8") as f:
                cls.orig_timer_sessions_json = f.read()

        cls.orig_config_data = None
        if os.path.exists(settings.CONFIG_FILE):
            with open(settings.CONFIG_FILE, "r", encoding="utf-8") as f:
                cls.orig_config_data = f.read()

        cls.orig_courses_data = None
        if os.path.exists(settings.COURSES_FILE):
            with open(settings.COURSES_FILE, "r", encoding="utf-8") as f:
                cls.orig_courses_data = f.read()

        cls.orig_deadlines_data = None
        if os.path.exists(settings.DEADLINES_FILE):
            with open(settings.DEADLINES_FILE, "r", encoding="utf-8") as f:
                cls.orig_deadlines_data = f.read()

        cls.orig_cf_cache_data = None
        if os.path.exists(settings.CF_CACHE_FILE):
            with open(settings.CF_CACHE_FILE, "r", encoding="utf-8") as f:
                cls.orig_cf_cache_data = f.read()

    @classmethod
    def _restore_courses(cls):
        from backend.services.db import db_save_courses
        if cls.orig_courses:
            db_save_courses(cls.orig_courses)

    @classmethod
    def _restore_deadlines(cls):
        from backend.services.db import db_save_deadlines
        if cls.orig_deadlines is not None:
            db_save_deadlines(cls.orig_deadlines)

    @classmethod
    def _restore_timer_sessions(cls):
        import os
        from backend.services.db import db_clear_all_timer_sessions, db_add_timer_session
        db_clear_all_timer_sessions()
        for s in reversed(cls.orig_timer_sessions or []):
            db_add_timer_session(s)
        if cls.orig_timer_sessions_json is not None and os.path.exists(cls.timer_sessions_file):
            with open(cls.timer_sessions_file, "w", encoding="utf-8") as f:
                f.write(cls.orig_timer_sessions_json)

    @classmethod
    def tearDownClass(cls):
        import os
        cls._restore_timer_sessions()
        cls._restore_courses()
        cls._restore_deadlines()
        if cls.orig_config_data is not None and os.path.exists(cls.config_file):
            with open(cls.config_file, "w", encoding="utf-8") as f:
                f.write(cls.orig_config_data)

        if cls.orig_courses_data is not None and os.path.exists(cls.courses_file):
            with open(cls.courses_file, "w", encoding="utf-8") as f:
                f.write(cls.orig_courses_data)

        if cls.orig_deadlines_data is not None and os.path.exists(cls.deadlines_file):
            with open(cls.deadlines_file, "w", encoding="utf-8") as f:
                f.write(cls.orig_deadlines_data)

        if cls.orig_cf_cache_data is not None and os.path.exists(cls.cf_cache_file):
            with open(cls.cf_cache_file, "w", encoding="utf-8") as f:
                f.write(cls.orig_cf_cache_data)

    def test_home_page(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode()
        self.assertNotIn("Weekly Academic Timetable", html)
        self.assertNotIn("Upcoming Contests", html)
        self.assertIn("Contests", html)
        self.assertIn("GB-202", html)
        self.assertIn("APJ AKB-407", html)
        # Verify Logo & Brand
        self.assertIn("/static/logo.svg", html)
        self.assertIn("OMNI", html)
        self.assertIn("DASH", html)
        # Verify STUDENT KIOSK is removed
        self.assertNotIn("STUDENT KIOSK", html)
        # Verify Direct APIs is removed and replaced with CF, CC, AC numbers
        self.assertNotIn("Direct APIs", html)
        self.assertIn("badge-cf", html)
        self.assertIn("badge-cc", html)
        self.assertIn("badge-ac", html)
        # Verify no duplicate logo in kiosk-header and no duplicate nav buttons in gamer bar
        self.assertNotIn("header-brand-wrap", html)
        self.assertNotIn("cf-analytics-nav-btn", html)
        # Verify Deadlines renamed to Events
        self.assertIn(">Events</", html)
        self.assertIn("event-countdown", html)

    def test_logo_asset_exists(self):
        resp = self.client.get("/static/logo.svg")
        self.assertEqual(resp.status_code, 200)
        svg_content = resp.data.decode()
        self.assertIn("<svg", svg_content)
        self.assertIn("facetTop", svg_content)

    def test_deadlines_nearest_on_top(self):
        from backend.services import load_deadlines
        deadlines = load_deadlines()
        # Verify that loaded uncompleted deadlines are sorted ascending by date (nearest first)
        uncompleted_dates = [d["due_date"] for d in deadlines if not d.get("completed", False)]
        self.assertEqual(uncompleted_dates, sorted(uncompleted_dates))

    def test_format_due_filter(self):
        from backend.views.pages import format_due
        formatted = format_due("2026-09-30T23:59")
        self.assertIn("30 Sep", formatted)
        self.assertIn("11:59 PM", formatted)

    def test_api_status(self):
        resp = self.client.get("/api/status")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "healthy")
        self.assertIn("current_time_ist", data)

    def test_api_contests(self):
        resp = self.client.get("/api/contests")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("contests", data)
        self.assertIn("last_updated_ist", data)

    def test_api_vitals(self):
        resp = self.client.get("/api/vitals")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("cpu_percent", data)
        self.assertIn("memory", data)
        self.assertIn("uptime", data)

    def test_healthz(self):
        resp = self.client.get("/healthz")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["service"], "omnidash")

    def test_api_stream(self):
        resp = self.client.get("/api/stream?once=1")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/event-stream", resp.mimetype)
        data = resp.get_data(as_text=True)
        self.assertIn("event: vitals", data)
        self.assertIn("event: cfstats", data)
        self.assertIn("event: contests", data)
        self.assertIn("event: ritual", data)

    def test_api_courses(self):
        # GET courses
        resp = self.client.get("/api/courses")
        self.assertEqual(resp.status_code, 200)
        courses = resp.get_json()
        self.assertIn("MSO-103", courses)

        # POST update course URL
        resp = self.client.post("/api/courses", json={"code": "MSO-103", "url": "https://classroom.google.com/test"})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["courses"]["MSO-103"]["url"], "https://classroom.google.com/test")

        # POST batch update course URLs
        resp_batch = self.client.post("/api/courses", json={
            "courses": {
                "MSO-103": "https://mso.example.com",
                "HSS-210": "https://hss.example.com",
                "CSC-201": "https://csc201.example.com"
            }
        })
        self.assertEqual(resp_batch.status_code, 200)
        batch_data = resp_batch.get_json()
        # Test DELETE course endpoint
        from backend.services.config import save_courses
        temp_courses = dict(batch_data["courses"])
        temp_courses["TEMP-999"] = {"name": "Temporary Course", "url": "https://temp.example.com"}
        save_courses(temp_courses)
        self.assertIn("TEMP-999", self.client.get("/api/courses").get_json())

        del_resp = self.client.delete("/api/courses/TEMP-999")
        self.assertEqual(del_resp.status_code, 200)
        self.assertNotIn("TEMP-999", self.client.get("/api/courses").get_json())

        # Immediately restore user's original courses data
        self._restore_courses()
        if self.orig_courses_data is not None:
            with open(self.courses_file, "w", encoding="utf-8") as f:
                f.write(self.orig_courses_data)

    def test_api_deadlines_crud(self):
        # Validation failure
        resp_err = self.client.post("/api/deadlines", json={"title": "No Date"})
        self.assertEqual(resp_err.status_code, 400)

        # 1. Add deadline
        resp = self.client.post("/api/deadlines", json={
            "title": "Test Assignment",
            "course": "CSC-201",
            "due_date": "2026-09-30T23:59"
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("deadlines", data)
        self.assertIsInstance(data["deadlines"], list)
        dl_id = data["deadline"]["id"]

        # 2. Toggle deadline
        resp_toggle = self.client.post(f"/api/deadlines/{dl_id}/toggle")
        self.assertEqual(resp_toggle.status_code, 200)
        self.assertIn("deadlines", resp_toggle.get_json())

        # 3. Delete deadline
        resp_del = self.client.delete(f"/api/deadlines/{dl_id}")
        self.assertEqual(resp_del.status_code, 200)
        self.assertIn("deadlines", resp_del.get_json())

        # Restore original deadlines data
        if self.orig_deadlines_data is not None:
            with open(self.deadlines_file, "w", encoding="utf-8") as f:
                f.write(self.orig_deadlines_data)

    def test_api_cf_stats(self):
        resp = self.client.get("/api/cf-stats")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("rating", data)
        self.assertIn("streak_days", data)

    def test_analytics_and_profile_pages(self):
        # Test /analytics
        resp = self.client.get("/analytics")
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode()
        self.assertIn("garvmehta991", html)
        self.assertIn("Garv Mehta", html)
        self.assertIn("Codeforces", html)
        self.assertIn("LeetCode", html)
        self.assertIn("CodeChef", html)
        self.assertIn("AtCoder", html)
        self.assertIn("HackerRank", html)
        self.assertIn("HackerEarth", html)
        self.assertNotIn("cpTimerPanel", html)
        self.assertNotIn("FOCUS TIMER", html)
        self.assertIn("Arena", html)
        self.assertNotIn("How the Daily Streak is Counted", html)
        self.assertNotIn("How Your Coder Level & XP Increases", html)
        self.assertNotIn("Multi-Platform Coding Profiles", html)
        self.assertNotIn("header-vitals-card", html)
        # Verify handle changing feature moved to Profile/Analytics (pencil button on avatar)
        self.assertIn("avatar-pencil-btn", html)
        self.assertIn("Edit Profile", html)
        self.assertIn("handleModalBackdrop", html)
        # Verify platform cards are direct links and bottom open buttons are removed
        self.assertNotIn("Open Codeforces Profile", html)
        self.assertNotIn("↗", html)

        # Verify restored level progression panel, visual telemetry cards, weekly consistency, and sync button
        self.assertNotIn("rating-milestone-panel", html)
        self.assertNotIn("RATING LADDER", html)
        self.assertNotIn("Live Solves Feed", html)
        self.assertIn("level-progression-panel", html)
        self.assertIn("cf-rating-card", html)
        self.assertIn("cf-tags-card", html)
        self.assertIn("leetcode-telemetry-card", html)
        self.assertIn("github-telemetry-card", html)
        self.assertIn("Weekly Consistency", html)
        self.assertIn("profileSyncBtn", html)

        # Test /profile alias
        resp_profile = self.client.get("/profile")
        self.assertEqual(resp_profile.status_code, 200)

    def test_api_profile(self):
        # 1. GET profile
        resp = self.client.get("/api/profile")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("profile", data)
        prof = data["profile"]
        self.assertIn("display_name", prof)
        self.assertIn("batch", prof)
        self.assertIn("target_role", prof)
        self.assertIn("cf_handle", prof)
        self.assertIn("handles", prof)

        # 2. POST update profile
        resp_post = self.client.post("/api/profile", json={
            "display_name": "Garv Mehta (Test)",
            "batch": "2024-2028 CS",
            "target_role": "Quantitative Researcher",
            "cf_handle": "garvmehta991",
            "handles": {
                "leetcode": "garv_lc",
                "codechef": "garv_cc",
                "atcoder": "garv_ac",
                "hackerrank": "garv_hr",
                "hackerearth": "garv_he",
                "github": "garv_gh"
            }
        })
        self.assertEqual(resp_post.status_code, 200)
        res = resp_post.get_json()
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["profile"]["display_name"], "Garv Mehta (Test)")
        self.assertEqual(res["profile"]["target_role"], "Quantitative Researcher")
        self.assertEqual(res["profile"]["handles"]["leetcode"], "garv_lc")

        # Immediately restore config data
        if self.orig_config_data is not None:
            with open(self.config_file, "w", encoding="utf-8") as f:
                f.write(self.orig_config_data)

    def test_updated_course_names(self):
        from backend.services import load_courses
        courses = load_courses()
        expected = {
            "CST-107": "Cryptography",
            "MSO-103": "Optimisation Models for Managers",
            "MSI-101": "Fundamentals of Management",
            "MAB-103": "Numerical Methods",
            "CSC-201": "Computer Organization & Architecture",
            "CSC-203": "Design and Analysis of Algorithms",
            "HSS-210": "Personality, Self & Consciousness",
        }
        for code, expected_name in expected.items():
            self.assertIn(code, courses)
            self.assertEqual(courses[code]["name"], expected_name)
            # Ensure Google Drive URLs are preserved
            if courses[code].get("url"):
                self.assertTrue(courses[code]["url"].startswith("https://drive.google.com/drive/folders/"))

    def test_arena_page(self):
        resp = self.client.get("/arena")
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode()
        self.assertIn("Timer", html)
        self.assertIn("Mental Math", html)
        self.assertIn("Typing", html)
        self.assertIn("timer-display", html)
        self.assertIn("timerStartPauseBtn", html)
        self.assertIn("zmProblemText", html)
        self.assertIn("zmStreakDigits", html)
        self.assertIn("zmSparklineChart", html)
        self.assertIn("typeCodeRender", html)
        self.assertIn("typeAlgoSelect", html)
        self.assertIn("typingResultsModal", html)
        self.assertIn("zenModeToggleBtn", html)
        self.assertNotIn("arena-handle-badge", html)
        self.assertIn("zm-unified-toolbar", html)
        self.assertNotIn("↗", html)
        # Verify collapsed session log history
        self.assertIn("sessionLogCount", html)
        self.assertIn("sessionLogList", html)
        self.assertIn("clearAllTimerSessionsBtn", html)

        # Verify Zetamac Authentic Mechanics
        self.assertIn("zmOpAdd", html)
        self.assertIn("zmOpSub", html)
        self.assertIn("zmOpMul", html)
        self.assertIn("zmOpDiv", html)
        self.assertIn("zmAddMin1", html)
        self.assertIn("zmSubMin1", html)
        self.assertIn("zmMulMin1", html)
        self.assertIn("zmDivMin1", html)
        self.assertIn("zmAnalyticsEmptyStrip", html)
        self.assertIn("zm-spartan-result", html)
        self.assertIn("You solved", html)
        self.assertIn("zmBreakdownToggleBtn", html)

    def test_timer_sessions_api_lifecycle(self):
        """Test timer sessions API: GET, POST, DELETE single, and DELETE all/clear."""
        # 1. Add session
        resp_add = self.client.post("/api/timer/sessions", json={"label": "Deep Work Sprint", "duration_ms": 1500000})
        self.assertEqual(resp_add.status_code, 200)
        added = resp_add.get_json()
        self.assertEqual(added["status"], "ok")
        session_id = added["session"]["id"]

        # 2. Get sessions
        resp_get = self.client.get("/api/timer/sessions")
        self.assertEqual(resp_get.status_code, 200)
        sessions = resp_get.get_json()["sessions"]
        self.assertTrue(any(s["id"] == session_id for s in sessions))

        # 3. Delete single session
        resp_del = self.client.delete("/api/timer/sessions", json={"id": session_id})
        self.assertEqual(resp_del.status_code, 200)
        self.assertEqual(resp_del.get_json()["status"], "ok")

        # 4. Verify deleted
        resp_get2 = self.client.get("/api/timer/sessions")
        sessions2 = resp_get2.get_json()["sessions"]
        self.assertFalse(any(s["id"] == session_id for s in sessions2))

        # 5. Add two sessions and clear all
        self.client.post("/api/timer/sessions", json={"label": "S1", "duration_ms": 300000})
        self.client.post("/api/timer/sessions", json={"label": "S2", "duration_ms": 600000})
        resp_clear = self.client.delete("/api/timer/sessions", json={"id": "all"})
        self.assertEqual(resp_clear.status_code, 200)
        self.assertTrue(resp_clear.get_json()["cleared"])

        # 6. Verify empty
        resp_get3 = self.client.get("/api/timer/sessions")
        self.assertEqual(len(resp_get3.get_json()["sessions"]), 0)

        # Immediately restore user's original timer sessions
        self._restore_timer_sessions()

    def test_cf_stats_and_sync_api(self):
        # Test /api/cf-stats
        resp = self.client.get("/api/cf-stats")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("solved_today", data)
        self.assertIn("streak_days", data)
        self.assertIn("rating", data)
        self.assertIn("recent_solves", data)

        # Test /api/config GET & POST
        resp_cfg = self.client.get("/api/config")
        self.assertEqual(resp_cfg.status_code, 200)
        cfg_data = resp_cfg.get_json()
        self.assertIn("cf_handle", cfg_data)
        self.assertIn("intern_target_date", cfg_data)
        self.assertIn("intern_target_compensation", cfg_data)

        # Test /api/refresh-cf (async accepted)
        resp_refresh = self.client.post("/api/refresh-cf")
        self.assertEqual(resp_refresh.status_code, 202)
        self.assertEqual(resp_refresh.get_json(), {"status": "accepted"})

    def test_war_room_elements_on_index(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode()
        self.assertIn("internWarRoom", html)
        # Minimalist countdown: target pio/ppo and company names removed from index
        self.assertNotIn("TARGET: ₹30L PIO", html)
        self.assertNotIn("₹80-90L PPO", html)
        self.assertIn("warRoomDays", html)
        self.assertNotIn("COUNTDOWN", html)
        self.assertNotIn("Target Countdown: 2027-08-01", html)
        self.assertNotIn("IIT ROORKEE INTERN DRIVE 2027", html)
        self.assertIn("commitmentsStreakDays", html)
        self.assertIn("Daily Quant Execution Ritual", html)
        self.assertIn("Mental Math", html)
        self.assertIn("Probability", html)
        # Verify puzzle card is kept in dedicated /puzzles and not cluttering main index
        self.assertNotIn("puzzleWidgetCard", html)
        self.assertNotIn("puzzle-widget-card", html)
        # Verify sub-meta noise was removed from countdown clock
        self.assertNotIn("countdown-sub-meta", html)
        self.assertNotIn("Precision: 1-Second Live Sync", html)
        self.assertNotIn("Target: June 1, 2027", html)
        # Verify actual IIT Roorkee intern drive target date (August 1, 2027)
        self.assertIn("2027-08-01", html)
        # Verify 2-column balanced layout with deep-links
        self.assertIn("war-room-2col", html)
        self.assertIn("war-room-countdown-col", html)
        self.assertNotIn("/systems", html)
        self.assertNotIn("↗", html)
        # Verify Course Links button is below timetable and not in header tools
        self.assertIn("timetable-links-btn", html)
        self.assertIn("Course Links", html)
        # Verify handle changing button removed from index
        self.assertNotIn("legend-hint", html)

    def test_quant_ritual_sprint4_markup(self):
        """Verify Sprint 4 markup is consistent and does not contain orphaned/colliding checkOs inputs."""
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode()
        self.assertIn('id="checkCourse"', html)
        self.assertNotIn('id="checkOs"', html)
        # Ensure input is immediately followed by custom-check-box for CSS adjacent selector
        self.assertIn('<input type="checkbox" id="checkCourse" class="commitment-checkbox" onchange="handleCommitmentChange(\'course\')">\n            <span class="custom-check-box"></span>', html)
        self.assertIn("Coursework", html)
        self.assertNotIn("Sprint 4:", html)


    def test_daily_ritual_compact_tray(self):
        """Verify the Daily Ritual checklist is minimalized into an embedded compact HUD tray and no floating elements."""
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode()

        # 1. Verify redundant in-flow box is removed from dashboard grid
        self.assertNotIn('id="dailyRitualCard"', html)
        self.assertNotIn('ritual-compact-card', html)

        # 2. Verify floating button that covers tables when scrolling is removed
        self.assertNotIn('id="ritualEdgeToggle"', html)

        # 3. Verify inline trigger in countdown header and top navbar
        self.assertIn('id="ritualToggleBtn"', html)
        self.assertIn('id="navRitualBtn"', html)
        self.assertIn('id="navRitualCount"', html)

        # 4. Verify compact terminal tray and counter
        self.assertIn('id="dailyRitualTray"', html)
        self.assertIn('daily-ritual-tray', html)
        self.assertIn('id="ritualTrayCounter"', html)

        # 5. Verify countdown quotes block below countdown digits
        self.assertIn('id="countdownQuoteBlock"', html)
        self.assertIn('id="dailyQuoteText"', html)
        self.assertIn('id="dailyQuoteAuthor"', html)

        # 6. Verify CSS contains compact tray rules and embedded panel backgrounds
        import glob
        css = ""
        for filepath in glob.glob("frontend/static/css/modules/*.css"):
            with open(filepath, "r", encoding="utf-8") as f:
                css += f.read()

        self.assertIn(".daily-ritual-tray", css)
        self.assertIn(".daily-ritual-tray.open", css)
        self.assertIn(".od-nav__ritual-btn", css)
        self.assertIn(".od-nav__timer", css)
        self.assertIn(".session-log-entry", css)
        self.assertIn(".session-del-btn", css)
        self.assertIn(".countdown-ritual-trigger", css)

        # 7. Verify top bar global timer is present alongside ritual across all pages
        for route in ["/", "/analytics", "/arena", "/drive", "/reference"]:
            r_page = self.client.get(route)
            self.assertEqual(r_page.status_code, 200)
            page_html = r_page.data.decode()
            self.assertIn('id="navGlobalTimer"', page_html)
            self.assertIn('id="navTimerDisplay"', page_html)
            self.assertIn('id="navTimerToggleBtn"', page_html)
            self.assertIn('id="navTimerStopBtn"', page_html)
            self.assertTrue('/static/js/global_timer.js' in page_html or '/static/js/global-timer.js' in page_html or '/static/js/timer-global.js' in page_html)
            # Verify global ritual tray is embedded directly on every page
            self.assertIn('id="dailyRitualTray"', page_html)
            self.assertIn('ritual-tray-heading">Ritual</span>', page_html)
            self.assertIn('title="Ritual (r)"', page_html)

    def test_api_puzzles_daily_and_random(self):
        resp_daily = self.client.get("/api/puzzles/daily")
        self.assertEqual(resp_daily.status_code, 200)
        data_daily = resp_daily.get_json()
        self.assertEqual(data_daily["status"], "ok")
        self.assertIn("puzzle", data_daily)
        self.assertIn("title", data_daily["puzzle"])
        self.assertIn("question", data_daily["puzzle"])

        resp_rand = self.client.get("/api/puzzles/random")
        self.assertEqual(resp_rand.status_code, 200)
        data_rand = resp_rand.get_json()
        self.assertEqual(data_rand["status"], "ok")
        self.assertIn("puzzle", data_rand)

    def test_roadmap_page_and_api(self):
        # 1. Verify /systems endpoint is completely removed (returns 404)
        resp_systems = self.client.get("/systems")
        self.assertEqual(resp_systems.status_code, 404)

        # 2. Verify legacy /roadmap returns 404 (use /drive directly)
        resp_rm = self.client.get("/roadmap")
        self.assertEqual(resp_rm.status_code, 404)

    def test_project_detail_pages(self):
        # Verify deprecated project endpoints return 404
        project_ids = ["order-matching-engine", "lsm-tree-storage", "raft-consensus-cluster"]
        for pid in project_ids:
            resp = self.client.get(f"/roadmap/{pid}")
            self.assertEqual(resp.status_code, 404, f"Expected 404 for removed project {pid}")

    def test_roadmap_markdown_routes(self):
        # Legacy /roadmap.md route removed
        resp = self.client.get("/roadmap.md")
        self.assertEqual(resp.status_code, 404)

        # /api/roadmap-file removed in Phase 1.4
        resp_file = self.client.get("/api/roadmap-file")
        self.assertEqual(resp_file.status_code, 404)

    def test_puzzles_page(self):
        # Test /puzzles redirect to unified /arena#puzzles
        resp = self.client.get("/puzzles")
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/arena#puzzles", resp.headers.get("Location", ""))

        # Test alias /quant redirect
        resp_alias = self.client.get("/quant")
        self.assertEqual(resp_alias.status_code, 302)
        self.assertIn("/arena#puzzles", resp_alias.headers.get("Location", ""))

        # Test unified /arena contains all puzzles UI & logic
        resp_arena = self.client.get("/arena")
        self.assertEqual(resp_arena.status_code, 200)
        html = resp_arena.data.decode()
        self.assertIn("katex", html.lower())
        self.assertIn("All Topics", html)
        self.assertIn("Xinfeng Zhou: Green Book", html)
        self.assertIn("puzzleCardContainer", html)
        self.assertIn("puzzles-view", html)
        self.assertIn("tabBtnPuzzles", html)
        # Verify noise removal: file paths, vitals ticker, 315 numbers, and arrows removed
        self.assertNotIn(settings.PUZZLES_FILE, html)
        self.assertNotIn("server-vitals-ticker", html)
        self.assertNotIn("Domain:</label>", html)
        self.assertNotIn("Source:</label>", html)
        self.assertNotIn("315 Problems", html)
        self.assertNotIn("↗", html)

    def test_puzzles_api(self):
        resp = self.client.get("/api/puzzles")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "ok")
        puzzles = data["puzzles"]
        self.assertIsInstance(puzzles, list)
        self.assertGreaterEqual(len(puzzles), 300)
        # Check that classic questions from Green Book & 50 Challenging Problems exist
        titles = [p.get("title") for p in puzzles]
        self.assertIn("The 100-Sided Die & Stopping Rule", titles)
        self.assertIn("Random Walk on a Hexagon", titles)
        self.assertIn("The Sock Drawer Odds", titles)
        self.assertIn("Birthday Paradox Exact Math", titles)
        self.assertIn("100 Prisoners and the Light Bulb", titles)

    def test_concepts_routes(self):
        # 1. HTML syllabus view: legacy /concepts route removed
        resp_redir = self.client.get("/concepts")
        self.assertEqual(resp_redir.status_code, 404)

        resp = self.client.get("/systems")
        self.assertEqual(resp.status_code, 404)

        # 2. Browser request to legacy /concepts.md route removed
        resp_doc = self.client.get("/concepts.md")
        self.assertEqual(resp_doc.status_code, 404)

        # 3. API alias removed in Phase 1.4
        resp_api = self.client.get("/api/concepts-file")
        self.assertEqual(resp_api.status_code, 404)

    def test_notion_docs_viewer(self):
        # Test legacy /docs/hft returns 404
        resp_hft = self.client.get("/docs/hft")
        self.assertEqual(resp_hft.status_code, 404)

        # Test legacy /docs/os returns 404
        resp_os = self.client.get("/docs/os")
        self.assertEqual(resp_os.status_code, 404)

        # Test /drive view
        resp_drive = self.client.get("/drive")
        self.assertEqual(resp_drive.status_code, 200)
        html_drive = resp_drive.data.decode()
        self.assertIn("Storage &amp; Document Drive", html_drive)
        self.assertIn("marked.min.js", html_drive)
        self.assertIn("highlight.min.js", html_drive)
        self.assertNotIn("OMNIDOCS", html_drive)

        # Verify vault tree endpoint returns valid JSON structure
        resp_tree = self.client.get("/api/vault/tree")
        self.assertEqual(resp_tree.status_code, 200)
        data = resp_tree.get_json()
        self.assertIn("files", data)
        self.assertIn("folders", data)

        # Test legacy /readme and /readme.md return 404
        resp_rm = self.client.get("/readme")
        self.assertEqual(resp_rm.status_code, 404)
        resp_rm_md = self.client.get("/readme.md")
        self.assertEqual(resp_rm_md.status_code, 404)

    def test_systems_vault_enhancements(self):
        resp = self.client.get("/systems")
        self.assertEqual(resp.status_code, 404)

    def test_docs_viewer_enhancements(self):
        resp = self.client.get("/drive")
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode()
        # Verify Drive Explorer and Vault Upload
        self.assertIn("drive-container", html)
        self.assertIn("drive-dropzone", html)
        self.assertIn("uploadModal", html)
        self.assertIn("btn-preview", html)
        self.assertIn("drive-search-input", html)

    def test_concepts_syllabus_enhancements(self):
        resp = self.client.get("/systems")
        self.assertEqual(resp.status_code, 404)

    def test_vault_drive_api_lifecycle(self):
        import io
        # 1. GET /api/vault/files
        resp = self.client.get("/api/vault/tree")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertIsInstance(data["files"], list)

        # 2. Upload a test document via POST /api/vault/upload
        test_filename = "test_study_notes.md"
        test_content = b"# Personal Study Notes\n\n- Low latency lock-free queue\n- Cache alignment alignas(64)"
        data_payload = {
            "file": (io.BytesIO(test_content), test_filename)
        }
        upload_resp = self.client.post("/api/vault/upload", data=data_payload, content_type="multipart/form-data")
        self.assertEqual(upload_resp.status_code, 200)
        upload_data = upload_resp.get_json()
        self.assertEqual(upload_data["status"], "ok")
        self.assertEqual(upload_data["filename"], test_filename)

        # 3. Verify file appears in list
        resp_after = self.client.get("/api/vault/files")
        files_after = resp_after.get_json()["files"]
        file_names = [f["name"] for f in files_after]
        self.assertIn(test_filename, file_names)

        # 4. View file directly in Drive
        view_resp = self.client.get(f"/drive?view=vault&file={test_filename}")
        self.assertEqual(view_resp.status_code, 200)
        view_html = view_resp.data.decode()
        self.assertIn("Storage &amp; Document Drive", view_html)

        # 5. Direct download /vault/test_study_notes.md
        raw_resp = self.client.get(f"/vault/{test_filename}")
        self.assertEqual(raw_resp.status_code, 200)
        self.assertIn(b"Low latency lock-free queue", raw_resp.data)

        # 6. Delete file via DELETE /api/vault/files/test_study_notes.md
        del_resp = self.client.delete(f"/api/vault/files/{test_filename}")
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(del_resp.get_json()["status"], "ok")

        # 7. Verify file is deleted
        resp_final = self.client.get("/api/vault/files")
        final_names = [f["name"] for f in resp_final.get_json()["files"]]
        self.assertNotIn(test_filename, final_names)

    def test_quant_puzzles_sanitization(self):
        """Verify all 315 puzzles in quant_puzzles.json are properly sanitized and valid."""
        import json
        import os
        import re
        with open(settings.PUZZLES_FILE, "r", encoding="utf-8") as f:
            puzzles = json.load(f)

        self.assertGreaterEqual(len(puzzles), 315)

        # Verify no unhandled LaTeX environments remain in question or solution
        valid_envs = {"aligned", "matrix", "pmatrix", "bmatrix", "cases", "array"}
        for p in puzzles:
            for field in ["question", "solution", "hint"]:
                text = p.get(field) or ""
                begins = re.findall(r"\\begin\{([^}]+)\}", text)
                for b in begins:
                    self.assertIn(b, valid_envs, f"Puzzle {p['id']} has invalid LaTeX environment: {b}")
                # Ensure no non-standard macros or broken delimiters
                self.assertNotIn(r"\disfrac", text, f"Puzzle {p['id']} contains raw \\disfrac")
                self.assertNotIn(r"\frac{}{}", text, f"Puzzle {p['id']} contains empty \\frac{{}}{{}}")
                self.assertNotIn(r"\footnote", text, f"Puzzle {p['id']} contains raw \\footnote")
                self.assertNotIn(r"\caption", text, f"Puzzle {p['id']} contains raw \\caption")
                self.assertNotIn(r"\textit", text, f"Puzzle {p['id']} contains raw \\textit")
                if r"\begin{array}" in text:
                    self.assertNotIn("@{", text, f"Puzzle {p['id']} contains unsupported @{{}} in array")

        # Verify Mosteller puzzles have clean HTML list and display math blocks
        mosteller_puzzles = [x for x in puzzles if "Mosteller" in x.get("source", "")]
        self.assertGreater(len(mosteller_puzzles), 0)
        has_puzzle_list = any('<ul class="puzzle-list">' in p.get("question", "") for p in mosteller_puzzles)
        self.assertTrue(has_puzzle_list)
        has_display_math = any(r"\[" in p.get("question", "") for p in mosteller_puzzles)
        self.assertTrue(has_display_math)
        for p in mosteller_puzzles:
            self.assertNotIn(r"\begin{itemize}", p.get("question", ""))
            self.assertNotIn(r"\begin{eqn}", p.get("solution", ""))
            self.assertNotIn(r"\disfrac", p.get("solution", ""))

        # Verify puzzles module contains formatPuzzleContent function
        puzzles_js_path = "frontend/static/js/modules/puzzles.js" if os.path.exists("frontend/static/js/modules/puzzles.js") else "frontend/static/js/modules/arena-puzzles.js"
        with open(puzzles_js_path, "r", encoding="utf-8") as f:
            arena_puzzles_js = f.read()
        self.assertIn("function formatPuzzleContent(rawText)", arena_puzzles_js)
        self.assertIn("@@KATEX_SLOT_", arena_puzzles_js)
        self.assertIn("katex-error-badge", arena_puzzles_js)

    def test_quant_puzzles_katex_slot_rendering(self):
        """Audit all 315 quant puzzles to guarantee no unreplaced KATEX_SLOT tokens or error badges."""
        import json
        import re

        with open("data/quant_puzzles.json", "r", encoding="utf-8") as f:
            puzzles = json.load(f)

        def format_puzzle_content(raw_text):
            if not raw_text:
                return ''
            math_blocks = []

            def stash_math(m):
                token = f"@@KATEX_SLOT_{len(math_blocks)}@@"
                math_blocks.append(m)
                return token

            s = re.sub(r'(\\\[[\s\S]*?\\\]|\$\$[\s\S]*?\$\$)', lambda m: stash_math(m.group(0)), raw_text)
            s = re.sub(r'(^|[^\\])(\$(?:\\.|[^$\\\n])+\$)', lambda m: m.group(1) + stash_math(m.group(2)), s)
            s = re.sub(r'^###\s+(.+)$', r'<h4 class="puzzle-subhead">\1</h4>', s, flags=re.MULTILINE)
            s = re.sub(r'^##\s+(.+)$', r'<h3 class="puzzle-subhead">\1</h3>', s, flags=re.MULTILINE)
            s = re.sub(r'\*\*([^*]+)\*\*/', r'<strong>\1</strong>', s)
            s = re.sub(r'__([^_]+)__', r'<strong>\1</strong>', s)
            s = re.sub(r'(^|[^\*])\*([^\*\s][^\*]*?[^\*\s])\*(?!\*)', r'\1<em>\2</em>', s)
            s = re.sub(r'```([\s\S]*?)```', r'<pre class="puzzle-verbatim"><code>\1</code></pre>', s)
            s = re.sub(r'`([^`]+)`', r'<code class="puzzle-inline-code">\1</code>', s)
            s = s.replace('\r\n', '\n')
            s = re.sub(r'\n{2,}', '<br><br>', s)
            s = s.replace('\n', '<br>')
            s = re.sub(r'(?:<br>\s*){3,}', '<br><br>', s)
            s = re.sub(r'<br>\s*(<(?:ul|ol|li|pre|div|h[1-6]|table|blockquote))', r'\1', s, flags=re.IGNORECASE)
            s = re.sub(r'(<\/(?:ul|ol|li|pre|div|h[1-6]|table|blockquote)>)\s*<br>', r'\1', s, flags=re.IGNORECASE)
            for i in range(len(math_blocks)):
                s = s.replace(f"@@KATEX_SLOT_{i}@@", math_blocks[i])
            s = re.sub(r'(?:@@|___|_)?KATEX_SLOT_\d+(?:@@|___|_)?', '<span class="katex-error-badge">[math rendering error]</span>', s)
            return s

        failed_slots = []
        error_badges = []
        for p in puzzles:
            for field in ['question', 'hint', 'solution']:
                text = p.get(field, '')
                formatted = format_puzzle_content(text)
                if 'KATEX_SLOT' in formatted:
                    failed_slots.append((p.get('id'), p.get('title'), field))
                if '[math rendering error]' in formatted:
                    error_badges.append((p.get('id'), p.get('title'), field))

        self.assertEqual(len(failed_slots), 0, f"Found unreplaced KATEX_SLOT tokens in: {failed_slots}")
        self.assertEqual(len(error_badges), 0, f"Found triggered math error badges in: {error_badges}")

        # Specifically verify problem #247 (Random point on disk)
        p247 = next(x for x in puzzles if str(x.get("id")) == "247")
        formatted_q247 = format_puzzle_content(p247["question"])
        self.assertNotIn("KATEX_SLOT", formatted_q247)
        self.assertIn("$x$", formatted_q247)
        self.assertIn("$y$", formatted_q247)

    def test_skills_arena_clock_size(self):
        """Verify Skills Arena clock is hero size and not overridden by 0.7rem."""
        resp = self.client.get("/arena")
        self.assertEqual(resp.status_code, 200)
        self.assertIn('id="timerDisplay"', resp.data.decode())
        import glob
        css = ""
        for filepath in glob.glob("frontend/static/css/modules/*.css"):
            with open(filepath, "r", encoding="utf-8") as f:
                css += f.read()


        # Ensure hero timer display exists
        self.assertIn("clamp(5.5rem", css)
        # Ensure .timer-display font-size: 0.7rem does NOT exist
        self.assertNotIn(".timer-display {\n  font-family: 'JetBrains Mono', monospace;\n  font-size: 0.7rem;", css)

    def test_digital_font_and_zen_mode_only_number(self):
        """Verify digital font token is used across clocks and Zen mode strictly displays only the number."""
        import glob
        css = ""
        for filepath in glob.glob("frontend/static/css/modules/*.css"):
            with open(filepath, "r", encoding="utf-8") as f:
                css += f.read()

        # 1. Verify --font-digital token defined with JetBrains Mono tabular-nums
        self.assertIn("--font-digital:", css)
        self.assertIn("JetBrains Mono", css)

        # 2. Verify clocks use --font-digital
        self.assertIn("var(--font-digital)", css)

        # 3. Verify Zen mode hides all controls and card chrome, displaying only the number
        self.assertIn("body.zen-mode-active .timer-ctrls", css)
        self.assertIn("body.zen-mode-active .timer-phase-pill", css)
        self.assertIn("body.zen-mode-active .timer-shortcut-hint", css)
        self.assertIn("body.zen-mode-active .zen-exit-floating-btn", css)
        self.assertIn("body.zen-mode-active .timer-display", css)

        # 4. Verify templates include self-hosted fonts.css containing JetBrains Mono
        resp_arena = self.client.get("/arena")
        self.assertIn("/static/fonts/fonts.css", resp_arena.data.decode())
        resp_index = self.client.get("/")
        self.assertIn("/static/fonts/fonts.css", resp_index.data.decode())

    def test_docs_vault_dark_button(self):
        """Verify Drive Explorer and Vault styling."""
        resp = self.client.get("/drive")
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode()
        self.assertIn("drive-container", html)
        self.assertIn("folder-card", html)
        import glob
        css = ""
        for filepath in glob.glob("frontend/static/css/modules/*.css"):
            with open(filepath, "r", encoding="utf-8") as f:
                css += f.read()


        self.assertIn(".drive-container", css)
        self.assertIn("@media (max-width: 768px)", css)
        self.assertIn(".arena-vol-widget", css)

    def test_systems_and_drive_unified(self):
        # /systems removed (404), /vault redirects to Drive
        resp_sys = self.client.get("/systems")
        self.assertEqual(resp_sys.status_code, 404)
        resp_vault = self.client.get("/vault")
        self.assertEqual(resp_vault.status_code, 302)

        # /drive and /storage aliases
        resp_drive = self.client.get("/drive")
        self.assertEqual(resp_drive.status_code, 200)
        resp_storage = self.client.get("/storage")
        self.assertEqual(resp_storage.status_code, 200)

        # Removed legacy redirects return 404
        self.assertEqual(self.client.get("/roadmap").status_code, 404)
        self.assertEqual(self.client.get("/concepts").status_code, 404)
        self.assertEqual(self.client.get("/docs").status_code, 404)
        self.assertEqual(self.client.get("/docs/hft").status_code, 404)
        # Active arena redirects
        self.assertEqual(self.client.get("/puzzles").status_code, 302)
        self.assertEqual(self.client.get("/quant").status_code, 302)

    def test_reference_and_help_documentation(self):
        """Verify /reference and /help routes, anchors, and corner links."""
        # Test /reference and /help 200 OK
        resp_ref = self.client.get("/reference")
        self.assertEqual(resp_ref.status_code, 200)
        html_ref = resp_ref.data.decode()

        resp_help = self.client.get("/help")
        self.assertEqual(resp_help.status_code, 200)

        # Verify all 7 section anchor IDs and contents
        sections = [
            ("focus-protocols", "Focus Protocols & Target Matrix"),
            ("keyboard-shortcuts", "Keyboard Shortcuts"),
            ("score-standards", "Industry Score Standards (120s Run)"),
            ("mental-shortcuts", "Mental Arithmetic Shortcuts"),
            ("typing-benchmarks", "CP Typing Speed Benchmarks"),
            ("cp-algorithms", "CP-Algorithms Library"),
            ("vault-specs", "Vault Ecosystem & Storage Specs"),
        ]
        for sec_id, title in sections:
            self.assertIn(f'id="{sec_id}"', html_ref)
            self.assertIn(title, html_ref)

        # Verify removed from Arena and Drive main views
        html_arena = self.client.get("/arena").data.decode()
        self.assertNotIn("timerSecondaryDeck", html_arena)
        self.assertNotIn("zmSecondaryDeck", html_arena)
        self.assertNotIn("typingSecondaryDeck", html_arena)
        self.assertIn('id="arenaRefLink"', html_arena)
        self.assertIn('/reference#focus-protocols', html_arena)

        html_drive = self.client.get("/drive").data.decode()
        self.assertNotIn("vaultQuickGuide", html_drive)
        self.assertIn('/reference#vault-specs', html_drive)

    def test_phase_4_mobile_responsiveness(self):
        """Verify Phase 4 mobile responsiveness: fixed bottom nav, 40px+ touch targets, 16px inputs, full-screen modals."""
        with open("frontend/static/css/modules/responsive.css", "r", encoding="utf-8") as f:
            css = f.read()

        # Fixed bottom dock on mobile
        self.assertIn(".od-nav__menu", css)
        self.assertIn("position: fixed", css)
        self.assertIn("bottom: 0", css)

        # Touch targets >= 40px
        self.assertIn("min-height: 40px", css)

        # iOS zoom prevention: font-size: 16px on inputs
        self.assertIn("font-size: 16px", css)

        # Edge-to-edge full-screen modals
        self.assertIn("100vw", css)
        self.assertIn("100vh", css)

        # Momentum scrolling containers
        self.assertIn(".arena-nav-pills", css)
        self.assertIn(".ref-jump-bar", css)
        self.assertIn(".drive-breadcrumbs", css)
        self.assertIn("-webkit-overflow-scrolling: touch", css)

        # Body bottom padding for dock
        self.assertIn("safe-area-inset-bottom", css)

        # Verify all main pages include instrument header & mobile-ready menu
        for route in ["/", "/profile", "/arena", "/drive", "/reference"]:
            resp = self.client.get(route)
            self.assertEqual(resp.status_code, 200, f"Route {route} failed")
            html = resp.data.decode()
            self.assertIn("od-nav", html)
            self.assertIn("od-nav__menu", html)
            self.assertIn("od-nav__link--dash", html)
            self.assertIn("od-nav__link--profile", html)
            self.assertIn("od-nav__link--arena", html)
            self.assertIn("od-nav__link--drive", html)

    def test_phase_5_external_drive_and_offline_vault(self):
        """Verify Phase 5: external drive mount detection, heartbeat, and graceful 503 handling when offline."""
        from unittest.mock import patch
        from backend.services.vault import is_vault_mounted, write_heartbeat

        # 1. Test status API
        resp_status = self.client.get("/api/vault/status")
        self.assertEqual(resp_status.status_code, 200)
        status_data = resp_status.get_json()
        self.assertEqual(status_data["status"], "ok")
        self.assertIn("mounted", status_data)
        self.assertIn("vault_dir", status_data)
        self.assertIn("removable_drives", status_data)
        self.assertIsInstance(status_data["removable_drives"], list)

        # 2. Local default mount check
        self.assertTrue(is_vault_mounted())
        self.assertTrue(write_heartbeat())

        # 3. Test heartbeat endpoint
        resp_hb = self.client.post("/api/vault/heartbeat")
        self.assertEqual(resp_hb.status_code, 200)
        self.assertEqual(resp_hb.get_json()["status"], "ok")

        # 4. Mock Drive Offline State
        with patch("api.v1.routes.vault.is_vault_mounted", return_value=False), \
             patch("backend.views.pages.is_vault_mounted", return_value=False):

            # API routes must return 503 (never 500)
            resp_tree = self.client.get("/api/vault/tree")
            self.assertEqual(resp_tree.status_code, 503)
            self.assertEqual(resp_tree.get_json()["error"], "drive_offline")

            resp_files = self.client.get("/api/vault/files")
            self.assertEqual(resp_files.status_code, 503)
            self.assertEqual(resp_files.get_json()["error"], "drive_offline")

            resp_upload = self.client.post("/api/vault/upload")
            self.assertEqual(resp_upload.status_code, 503)
            self.assertEqual(resp_upload.get_json()["error"], "drive_offline")

            resp_mkdir = self.client.post("/api/vault/mkdir", json={"path": "test"})
            self.assertEqual(resp_mkdir.status_code, 503)
            self.assertEqual(resp_mkdir.get_json()["error"], "drive_offline")

            # Direct raw download returns 503
            resp_raw = self.client.get("/vault/non_existent.md")
            self.assertEqual(resp_raw.status_code, 503)

            # Drive page renders cleanly (200 OK) with offline banner
            resp_drive = self.client.get("/drive")
            self.assertEqual(resp_drive.status_code, 200)
            html_drive = resp_drive.data.decode()
            self.assertIn("driveOfflineBanner", html_drive)
            self.assertIn("Vault Drive Offline", html_drive)

            # No other page breaks! All core views return 200 OK
            for route in ["/", "/profile", "/arena", "/reference"]:
                self.assertEqual(self.client.get(route).status_code, 200)

    def test_phase_6_gmail_event_connector(self):
        """Verify Phase 6: Gmail event reader, SQLite candidate storage, and one-tap save/dismiss API."""
        from backend.services.db import (
            db_save_inbox_token,
            db_get_inbox_token,
            db_delete_inbox_token,
            db_save_inbox_item,
            db_get_inbox_item,
        )

        # 1. Test token persistence lifecycle
        db_delete_inbox_token("test_user")
        self.assertIsNone(db_get_inbox_token("test_user"))
        token_payload = {
            "id": "test_user",
            "access_token": "ya29.test_token_sample",
            "refresh_token": "1//test_refresh_token_sample",
            "token_expiry": "2030-01-01T00:00:00",
            "scopes": "https://www.googleapis.com/auth/gmail.readonly",
        }
        self.assertTrue(db_save_inbox_token(token_payload))
        saved_token = db_get_inbox_token("test_user")
        self.assertIsNotNone(saved_token)
        self.assertEqual(saved_token["access_token"], "ya29.test_token_sample")
        db_delete_inbox_token("test_user")

        # 2. Test candidate insertion and deduplication
        msg_id = "test_msg_998877"
        candidate = {
            "id": "cand_12345",
            "msg_id": msg_id,
            "subject": "MSO-103 Quiz 2 Announcement",
            "sender": "prof@iitr.ac.in",
            "snippet": "Quiz 2 is scheduled for Friday 5pm. Please prepare chapters 3 and 4.",
            "guessed_date": "2027-10-20T17:00:00+05:30",
            "course": "MSO-103",
            "status": "pending",
        }
        # First insert succeeds
        self.assertTrue(db_save_inbox_item(candidate))
        # Second insert with same msg_id is safely ignored (deduplicated)
        self.assertFalse(db_save_inbox_item(candidate))

        # 3. Test listing via API
        resp = self.client.get("/api/inbox")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertIn("items", data)
        self.assertTrue(any(i["id"] == "cand_12345" for i in data["items"]))

        # 4. Test Save to Schedule
        save_resp = self.client.post("/api/inbox/cand_12345/save")
        self.assertEqual(save_resp.status_code, 200)
        save_data = save_resp.get_json()
        self.assertEqual(save_data["status"], "ok")

        # Verify item status changed from pending
        saved_item = db_get_inbox_item("cand_12345")
        self.assertEqual(saved_item["status"], "saved")

        # Verify deadline was created
        dls_resp = self.client.get("/api/deadlines")
        dls = dls_resp.get_json()
        self.assertTrue(any("MSO-103 Quiz 2" in d.get("title", "") for d in dls))

        # 5. Test Dismiss Candidate
        cand2 = {
            "id": "cand_dismiss_6789",
            "msg_id": "msg_dismiss_6789",
            "subject": "Optional Seminar on Quantum Computing",
            "sender": "seminar@iitr.ac.in",
            "snippet": "Guest lecture tomorrow 4pm",
            "guessed_date": "2027-10-21T16:00:00+05:30",
            "course": "",
            "status": "pending",
        }
        db_save_inbox_item(cand2)
        dismiss_resp = self.client.post("/api/inbox/cand_dismiss_6789/dismiss")
        self.assertEqual(dismiss_resp.status_code, 200)
        dismissed_item = db_get_inbox_item("cand_dismiss_6789")
        self.assertEqual(dismissed_item["status"], "dismissed")

        # 6. Verify dashboard index contains inbox section markup
        dash_resp = self.client.get("/")
        self.assertEqual(dash_resp.status_code, 200)
        dash_html = dash_resp.data.decode()
        self.assertIn('id="section-inbox"', dash_html)
        self.assertIn('id="inboxListContainer"', dash_html)

    def test_phase_7_data_integrity_and_stable_puzzles(self):
        """Phase 7: Test stable content-hash puzzle IDs, legacy marks migration, and SQLite mastery source of truth."""
        from backend.services.puzzles import (
            load_quant_puzzles,
            compute_puzzle_id,
            migrate_legacy_puzzle_identifier,
        )
        from backend.services.db import (
            db_set_puzzle_mastered,
            db_is_puzzle_mastered,
            db_get_mastered_puzzle_ids,
            db_bulk_sync_mastered_puzzles,
        )

        # 1. Verify stable puzzle IDs
        puzzles = load_quant_puzzles()
        self.assertGreater(len(puzzles), 0)
        p0 = puzzles[0]
        expected_hash = compute_puzzle_id(p0.get("title", ""), p0.get("question", ""))
        self.assertEqual(len(p0["id"]), 40)
        self.assertEqual(p0["id"], expected_hash)
        # Verify positional_id is preserved
        self.assertEqual(p0.get("positional_id"), 1)

        # 2. Verify legacy identifier migration
        # Match by stable hash
        self.assertEqual(migrate_legacy_puzzle_identifier(p0["id"]), p0["id"])
        # Match by title
        self.assertEqual(migrate_legacy_puzzle_identifier(p0["title"]), p0["id"])
        # Match by 1-based index
        self.assertEqual(migrate_legacy_puzzle_identifier(1), p0["id"])
        self.assertEqual(migrate_legacy_puzzle_identifier("1"), p0["id"])

        # 3. Test SQLite Server Source of Truth CRUD
        test_id = p0["id"]
        # Ensure clean state
        db_set_puzzle_mastered(test_id, mastered=False)
        self.assertFalse(db_is_puzzle_mastered(test_id))

        # Mark mastered
        ok = db_set_puzzle_mastered(test_id, title=p0["title"], mastered=True)
        self.assertTrue(ok)
        self.assertTrue(db_is_puzzle_mastered(test_id))
        mastered_list = db_get_mastered_puzzle_ids()
        self.assertIn(test_id, mastered_list)

        # Unmark mastered
        db_set_puzzle_mastered(test_id, mastered=False)
        self.assertFalse(db_is_puzzle_mastered(test_id))

        # 4. Test Bulk Sync with Legacy Identifiers (titles + indices + hashes)
        p1 = puzzles[1] if len(puzzles) > 1 else p0
        synced = db_bulk_sync_mastered_puzzles([p0["title"], 2, p1["id"]])
        self.assertIn(p0["id"], synced)
        self.assertIn(p1["id"], synced)
        self.assertTrue(db_is_puzzle_mastered(p0["id"]))
        self.assertTrue(db_is_puzzle_mastered(p1["id"]))

        # 5. Test API Endpoints
        # GET /api/puzzles/mastered
        resp_m = self.client.get("/api/puzzles/mastered")
        self.assertEqual(resp_m.status_code, 200)
        data_m = resp_m.get_json()
        self.assertEqual(data_m["status"], "ok")
        self.assertIn(p0["id"], data_m["mastered"])

        # POST /api/puzzles/<id>/master toggle
        resp_post = self.client.post(f"/api/puzzles/{p0['id']}/master", json={"mastered": False})
        self.assertEqual(resp_post.status_code, 200)
        data_post = resp_post.get_json()
        self.assertFalse(data_post["mastered"])
        self.assertFalse(db_is_puzzle_mastered(p0["id"]))

        # POST /api/puzzles/mastered/sync
        resp_sync = self.client.post("/api/puzzles/mastered/sync", json={"mastered": [p0["title"]]})
        self.assertEqual(resp_sync.status_code, 200)
        data_sync = resp_sync.get_json()
        self.assertIn(p0["id"], data_sync["mastered"])
        self.assertTrue(db_is_puzzle_mastered(p0["id"]))

        # 6. Verify storage.js assets & migration version
        resp_storage = self.client.get("/static/js/utils/storage.js")
        self.assertEqual(resp_storage.status_code, 200)
        storage_code = resp_storage.data.decode()
        self.assertIn("STORAGE_VERSION = 2", storage_code)
        self.assertIn("omnidash:", storage_code)

        # Clean up test marks
        db_set_puzzle_mastered(p0["id"], mastered=False)
        db_set_puzzle_mastered(p1["id"], mastered=False)

    def test_phase_8_polish_and_professional_practices(self):
        """Phase 8: Structured logging, fail-fast env validation, PWA shell/icons, and kiosk healthz check."""
        import os
        from backend.core.config import settings
        from backend.core.logging_config import setup_logging, LOG_FILE

        # 1. Structured logging setup
        setup_logging()
        import logging
        test_logger = logging.getLogger("omnidash.test")
        test_logger.info("Structured logging test message")
        self.assertTrue(os.path.exists(LOG_FILE))

        # 2. PWA manifest and icons
        resp_manifest = self.client.get("/manifest.json")
        self.assertEqual(resp_manifest.status_code, 200)
        manifest_data = resp_manifest.get_json()
        self.assertEqual(manifest_data["name"], "OmniDash — Mission Control")
        icon_srcs = [i["src"] for i in manifest_data["icons"]]
        self.assertIn("/static/icon-192.png", icon_srcs)
        self.assertIn("/static/icon-512.png", icon_srcs)
        self.assertIn("/static/icon-maskable.png", icon_srcs)

        # Verify icon assets return 200
        self.assertEqual(self.client.get("/static/icon-192.png").status_code, 200)
        self.assertEqual(self.client.get("/static/icon-512.png").status_code, 200)
        self.assertEqual(self.client.get("/static/apple-touch-icon.png").status_code, 200)

        # 3. Service worker shell file
        resp_sw = self.client.get("/sw.js")
        self.assertEqual(resp_sw.status_code, 200)
        sw_content = resp_sw.data.decode()
        self.assertIn("omnidash-shell", sw_content)
        self.assertIn("/static/css/style.css", sw_content)
        self.assertIn("/static/js/utils/storage.js", sw_content)

        # 4. Kiosk readiness probe /healthz
        resp_healthz = self.client.get("/healthz")
        self.assertEqual(resp_healthz.status_code, 200)
        health_data = resp_healthz.get_json()
        self.assertEqual(health_data["status"], "ok")
        self.assertEqual(health_data["service"], "omnidash")

        # 5. Verify launch_kiosk.sh uses /healthz
        kiosk_script = os.path.join(settings.BASE_DIR, "scripts", "launch_kiosk.sh")
        self.assertTrue(os.path.exists(kiosk_script))
        with open(kiosk_script, "r", encoding="utf-8") as f:
            script_text = f.read()
            self.assertIn("/healthz", script_text)

        # 6. Requirements files exist and are separated
        req_file = os.path.join(settings.BASE_DIR, "requirements.txt")
        dev_req_file = os.path.join(settings.BASE_DIR, "requirements-dev.txt")
        self.assertTrue(os.path.exists(req_file))
        self.assertTrue(os.path.exists(dev_req_file))

    def test_arena_timer_preset_enhancements(self):
        """Verify emoji removal from 90m DWU, dual sprint configuration, and custom minutes popover redesign."""
        resp = self.client.get("/arena")
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode("utf-8")

        # 1. Emoji removed from 90m DWU
        self.assertNotIn("⚡ 90m DWU", html)
        self.assertIn("90m DWU", html)

        # 2. Dual sprint configuration exists
        self.assertIn('data-mode="dual"', html)
        self.assertIn('data-secs1="900"', html)
        self.assertIn('data-secs2="1200"', html)
        self.assertIn('Dual Sprint (15m+20m)', html)
        self.assertIn('id="timerSkipPhaseBtn"', html)

        # 3. Custom minutes popover redesign markup
        self.assertIn('id="timerCustomWrap"', html)
        self.assertIn('id="timerCustomBtn"', html)
        self.assertIn('id="timerCustomPopover"', html)
        self.assertIn('id="timerCustomMinInput"', html)
        self.assertIn('id="timerCustomGoBtn"', html)
        self.assertIn('id="timerCustomCancelBtn"', html)
        self.assertIn('data-mins="15"', html)
        self.assertIn('data-mins="20"', html)
        self.assertIn('data-mins="30"', html)
        self.assertIn('data-mins="60"', html)

        # 4. Check CSS styles in arena.css
        with open("frontend/static/css/modules/arena.css", "r", encoding="utf-8") as f:
            css = f.read()
        self.assertIn(".timer-custom-popover", css)
        self.assertIn(".timer-custom-chip", css)
        self.assertIn('.timer-phase-pill[data-phase="1"]', css)
        self.assertIn('#timerSkipPhaseBtn', css)

        # 5. Check JS logic in timer.js and timer-global.js
        with open("frontend/static/js/modules/timer.js", "r", encoding="utf-8") as f:
            js = f.read()
        self.assertIn("mode === 'dual'", js)
        self.assertIn("skipPhase", js)
        self.assertIn("setCustomMinutes", js)
        self.assertIn("PHASE 1: THINK", js)
        self.assertIn("PHASE 2: CODE", js)

        with open("frontend/static/js/timer-global.js", "r", encoding="utf-8") as f:
            gjs = f.read()
        self.assertIn("skipPhase()", gjs)


if __name__ == "__main__":
    unittest.main()
