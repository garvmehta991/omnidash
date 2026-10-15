"""
Automated verification suite for OmniDash low-maintenance practices:
1. Single source of truth in app/core/config.py
2. Version-pinned dependencies in requirements.txt
3. All API endpoints return valid JSON (under both /api and /api/v1)
4. SQLite database connectivity and schema integrity
5. Extensible Typing DB (/api/v1/typing) lazy load + password-protected admin append
6. Ritual badge plain-text '0/4' indicator and enlarged hit area
7. Arena & Drive refactored Jinja partials
8. Gzip compression and Gunicorn preload/max-requests settings
"""

import gzip
import os
import unittest

from backend.factory import create_app
from backend.core.config import settings
from backend.services.db import db_conn, init_db


class TestLowMaintenanceAndFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()
        cls.orig_typing = None
        if os.path.exists(settings.TYPING_SNIPPETS_FILE):
            with open(settings.TYPING_SNIPPETS_FILE, "r", encoding="utf-8") as f:
                cls.orig_typing = f.read()
        cls.stats_file = os.path.join(settings.TYPING_DIR, "stats.json")
        cls.orig_typing_stats = None
        if os.path.exists(cls.stats_file):
            with open(cls.stats_file, "r", encoding="utf-8") as f:
                cls.orig_typing_stats = f.read()

    @classmethod
    def tearDownClass(cls):
        if cls.orig_typing is not None and os.path.exists(settings.TYPING_SNIPPETS_FILE):
            with open(settings.TYPING_SNIPPETS_FILE, "w", encoding="utf-8") as f:
                f.write(cls.orig_typing)
        if cls.orig_typing_stats is not None:
            with open(cls.stats_file, "w", encoding="utf-8") as f:
                f.write(cls.orig_typing_stats)
        elif os.path.exists(cls.stats_file):
            os.remove(cls.stats_file)

    def test_single_source_of_truth_config(self):
        """Verify all paths, constants, and feature flags live in app/core/config.py."""
        self.assertTrue(os.path.isdir(settings.BASE_DIR))
        self.assertTrue(os.path.isdir(settings.DATA_DIR))
        self.assertTrue(os.path.isdir(settings.TYPING_DIR))
        self.assertIsInstance(settings.FEATURES, dict)
        self.assertTrue(settings.FEATURES.get("typing_db"))
        self.assertTrue(settings.FEATURES.get("drive_preview"))
        self.assertTrue(settings.FEATURES.get("gzip_compression"))
        self.assertTrue(len(settings.ALLOWED_NETWORKS) >= 3)

    def test_version_pinned_requirements(self):
        """Verify requirements.txt pins exact dependency versions with '=='."""
        req_path = os.path.join(settings.BASE_DIR, "requirements.txt")
        self.assertTrue(os.path.exists(req_path))
        with open(req_path, "r", encoding="utf-8") as f:
            lines = [
                line.strip()
                for line in f.readlines()
                if line.strip() and not line.strip().startswith("#")
            ]
        self.assertGreaterEqual(len(lines), 4)
        for line in lines:
            self.assertIn("==", line, f"Dependency not version-pinned in requirements.txt: {line}")

    def test_sqlite_database_open_and_query(self):
        """Verify the SQLite database can be opened and queried across all core tables."""
        init_db()
        self.assertTrue(os.path.exists(settings.DB_FILE))
        with db_conn() as conn:
            cursor = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
            tables = {row["name"] for row in cursor.fetchall()}
            for expected_table in ("timer_sessions", "deadlines", "courses", "system_config"):
                self.assertIn(expected_table, tables)

            # Execute read queries on each table
            for tbl in ("timer_sessions", "deadlines", "courses", "system_config"):
                row = conn.execute(f"SELECT COUNT(*) AS cnt FROM {tbl}").fetchone()
                self.assertIsNotNone(row)
                self.assertGreaterEqual(row["cnt"], 0)

    def test_all_api_endpoints_return_valid_json(self):
        """Verify that every JSON API endpoint responds with HTTP 200 and valid JSON."""
        endpoints = [
            "/api/status",
            "/api/v1/status",
            "/api/contests",
            "/api/vitals",
            "/api/courses",
            "/api/cf-stats",
            "/api/config",
            "/api/profile",
            "/api/timer/sessions",
            "/api/puzzles",
            "/api/puzzles/daily",
            "/api/puzzles/random",
            "/api/vault/tree",
            "/api/vault/files",
            "/api/typing",
            "/api/v1/typing",
        ]
        for ep in endpoints:
            resp = self.client.get(ep)
            self.assertEqual(resp.status_code, 200, f"Endpoint {ep} returned {resp.status_code}")
            self.assertIn("application/json", resp.headers.get("Content-Type", ""), f"{ep} is not JSON")
            payload = resp.get_json()
            self.assertIsNotNone(payload, f"Endpoint {ep} did not return valid JSON")

    def test_typing_db_lazy_api_and_admin_append(self):
        """Verify /api/v1/typing loads comprehensive snippets from data/typing/ and supports password-protected append."""
        resp = self.client.get("/api/v1/typing")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertGreaterEqual(data["total"], 150)
        # Verify CP-algorithms
        self.assertTrue(any(s["id"] == "dijkstra" for s in data["snippets"]))
        self.assertTrue(any(s["id"] == "binpow" for s in data["snippets"]))
        # Verify Decision Lab Biases
        self.assertTrue(any(s["category"] == "biases" and s["id"] == "anchoring_bias" for s in data["snippets"]))
        # Verify Complexity Explorables
        self.assertTrue(any(s["category"] == "complexity" and s["id"] == "flock_n_roll" for s in data["snippets"]))

        # Verify arena nav only says 'Typing' and no longer 'Code Typing'
        resp_arena = self.client.get("/arena")
        arena_html = resp_arena.data.decode()
        self.assertIn("<span>Typing</span>", arena_html)
        self.assertNotIn("<span>Code Typing</span>", arena_html)

        # 1. Reject invalid admin password
        bad_resp = self.client.post(
            "/api/v1/typing",
            json={
                "password": "wrong-password",
                "title": "Test Snippet",
                "category": "graphs",
                "code": "void test() {}",
            },
        )
        self.assertEqual(bad_resp.status_code, 401)

        # 2. Accept valid admin password and append snippet
        good_resp = self.client.post(
            "/api/v1/typing",
            json={
                "password": settings.ADMIN_PASSWORD,
                "title": "Heavy-Light Decomposition",
                "category": "trees",
                "categoryLabel": "Trees",
                "code": "int query_path(int u, int v) {\n    int res = 0;\n    for (; head[u] != head[v]; v = parent[head[v]]) {\n        if (depth[head[u]] > depth[head[v]]) swap(u, v);\n        res = max(res, seg_query(1, 0, n - 1, pos[head[v]], pos[v]));\n    }\n    if (depth[u] > depth[v]) swap(u, v);\n    return max(res, seg_query(1, 0, n - 1, pos[u], pos[v]));\n}",
            },
        )
        self.assertEqual(good_resp.status_code, 200)
        good_data = good_resp.get_json()
        self.assertEqual(good_data["status"], "ok")
        self.assertEqual(good_data["snippet"]["id"], "heavy_light_decomposition")

        # 3. Verify typing stats persistence endpoint (/api/v1/typing/stats)
        stats_post = self.client.post(
            "/api/v1/typing/stats",
            json={
                "runs": 3,
                "bestWpm": 88,
                "totalWpmSum": 240,
                "totalCorrectKeys": 600,
                "totalKeysTyped": 610,
                "snippetPbs": {"binpow": 88},
                "completedIds": ["binpow", "extgcd", "dsu"],
                "lastSnippetId": "dsu",
            },
        )
        self.assertEqual(stats_post.status_code, 200)
        stats_get = self.client.get("/api/v1/typing/stats").get_json()
        self.assertEqual(stats_get["stats"]["runs"], 3)
        self.assertIn("binpow", stats_get["stats"]["completedIds"])

    def test_ritual_badge_plain_text_and_partials(self):
        """Verify simplified '0/4' ritual badge and Arena/Drive Jinja partials."""
        resp_home = self.client.get("/")
        self.assertEqual(resp_home.status_code, 200)
        html_home = resp_home.data.decode()
        self.assertIn('id="navRitualCount">0/4</span>', html_home)
        self.assertNotIn("od-nav__ritual-dot", html_home)
        self.assertNotIn("ritual-trigger-arrow", html_home)

        # Verify partials exist on disk and render inside Arena & Drive
        arena_partial = os.path.join(settings.BASE_DIR, "frontend", "templates", "partials", "arena_nav.html")
        drive_partial = os.path.join(settings.BASE_DIR, "frontend", "templates", "partials", "drive_toolbar.html")
        self.assertTrue(os.path.exists(arena_partial))
        self.assertTrue(os.path.exists(drive_partial))

        resp_arena = self.client.get("/arena")
        self.assertEqual(resp_arena.status_code, 200)
        html_arena = resp_arena.data.decode()
        self.assertIn("typeAddSnippetBtn", html_arena)
        self.assertIn("typingAdminModal", html_arena)

        resp_drive = self.client.get("/drive")
        self.assertEqual(resp_drive.status_code, 200)
        html_drive = resp_drive.data.decode()
        self.assertIn("driveBreadcrumbs", html_drive)
        self.assertIn("previewModal", html_drive)

    def test_gzip_compression_and_gunicorn_config(self):
        """Verify gzip compression on HTTP responses and Gunicorn preload/max_requests config."""
        resp = self.client.get("/api/v1/typing", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("Content-Encoding"), "gzip")
        decompressed = gzip.decompress(resp.data).decode("utf-8")
        self.assertIn('"snippets"', decompressed)

        gunicorn_path = os.path.join(settings.BASE_DIR, "gunicorn.conf.py")
        with open(gunicorn_path, "r", encoding="utf-8") as f:
            g_conf = f.read()
        self.assertIn("preload_app = True", g_conf)
        self.assertIn("max_requests = 1000", g_conf)

    def test_sse_worker_safety_and_watcher_lock(self):
        """Verify SSE worker thread safety, client cap 503, disconnect release, and flock watcher singleton."""
        import importlib.util
        from api.v1.routes import stream as stream_mod

        # 1. Bounded SSE client cap returns 503
        initial = stream_mod._active_clients
        try:
            stream_mod._active_clients = stream_mod.MAX_SSE_CLIENTS
            resp = self.client.get("/api/stream")
            self.assertEqual(resp.status_code, 503)
            self.assertIn("SSE connection pool full", resp.get_json()["error"])
        finally:
            stream_mod._active_clients = initial

        # 2. Releasing client on response close
        resp = self.client.get("/api/stream")
        self.assertEqual(stream_mod._active_clients, 1)
        resp.close()
        self.assertEqual(stream_mod._active_clients, 0)

        # 3. Flocking in gunicorn.conf.py ensures single-watcher startup (isolated from running daemons)
        import tempfile
        test_lock = os.path.join(tempfile.gettempdir(), f"test_watchers_{os.getpid()}.lock")
        old_lock_env = os.environ.get("OMNIDASH_WATCHER_LOCK_PATH")
        os.environ["OMNIDASH_WATCHER_LOCK_PATH"] = test_lock
        try:
            gunicorn_path = os.path.join(settings.BASE_DIR, "gunicorn.conf.py")
            spec = importlib.util.spec_from_file_location("gconf", gunicorn_path)
            gconf = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(gconf)

            self.assertTrue(gconf._try_acquire_watcher_lock())
            gconf._release_watcher_lock()
            self.assertIsNone(gconf._watcher_lock_fd)
        finally:
            if old_lock_env is not None:
                os.environ["OMNIDASH_WATCHER_LOCK_PATH"] = old_lock_env
            else:
                os.environ.pop("OMNIDASH_WATCHER_LOCK_PATH", None)
            if os.path.exists(test_lock):
                try:
                    os.remove(test_lock)
                except OSError:
                    pass

    def test_api_500_hardening_malformed_bodies(self):
        """Verify mutating endpoints return 400 with JSON error on malformed/non-dict bodies and invalid types."""
        endpoints = [
            ("POST", "/api/courses", [1, 2, 3]),
            ("POST", "/api/config", [1, 2, 3]),
            ("POST", "/api/cf-stats", [1, 2, 3]),
            ("POST", "/api/profile", [1, 2, 3]),
            ("POST", "/api/cf-handle", [1, 2, 3]),
            ("POST", "/api/deadlines", [1, 2, 3]),
            ("POST", "/api/timer/sessions", [1, 2, 3]),
            ("DELETE", "/api/timer/sessions", [1, 2, 3]),
            ("POST", "/api/typing", [1, 2, 3]),
            ("POST", "/api/typing/stats", [1, 2, 3]),
            ("POST", "/api/vault/mkdir", [1, 2, 3]),
            ("POST", "/api/vault/rename", [1, 2, 3]),
            ("POST", "/api/vault/delete", [1, 2, 3]),
            ("POST", "/api/vault/batch-delete", [1, 2, 3]),
            ("POST", "/api/vault/move", [1, 2, 3]),
            ("POST", "/api/typing", {"code": 123}),
        ]

        for method, ep, body in endpoints:
            if method == "POST":
                r = self.client.post(ep, json=body)
            else:
                r = self.client.delete(ep, json=body)
            self.assertEqual(
                r.status_code,
                400,
                f"{method} {ep} returned {r.status_code}, expected 400. Body: {r.get_data(as_text=True)}"
            )
            self.assertTrue(r.is_json)

        # Search routes should never return 500
        sr = self.client.get("/api/search?q=test")
        self.assertEqual(sr.status_code, 200)
        reindex_r = self.client.post("/api/search/reindex")
        self.assertIn(reindex_r.status_code, (200, 400))

    def test_nav_theming_drive_columns_and_dashboard_header(self):
        """Verify nav color coding, Drive list column sizing, and dashboard header quote/time layout."""
        # 1. Nav color classes rendered in HTML
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode()
        self.assertIn("od-nav__link--dash", html)
        self.assertIn("od-nav__link--profile", html)
        self.assertIn("od-nav__link--arena", html)
        self.assertIn("od-nav__link--drive", html)
        self.assertIn("od-nav__icon", html)
        self.assertIn("od-nav__label", html)

        # 2. Nav color CSS definitions in components.css (alias: 01b_components.css)
        css_components_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "components.css")
        if not os.path.exists(css_components_path):
            css_components_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "01b_components.css")
        with open(css_components_path, "r", encoding="utf-8") as f:
            css_comp = f.read()
        self.assertIn(".od-nav__link--dash.active", css_comp)
        self.assertIn("border-bottom-color: var(--ok);", css_comp)
        self.assertIn(".od-nav__link--profile.active", css_comp)
        self.assertIn("#3b82f6", css_comp)
        self.assertIn(".od-nav__link--arena.active", css_comp)
        self.assertIn("#ef4444", css_comp)
        self.assertIn(".od-nav__link--drive.active", css_comp)
        self.assertIn("#eab308", css_comp)
        self.assertIn(".od-nav__icon", css_comp)
        self.assertIn(".od-nav__label", css_comp)
        self.assertIn(".od-nav__link:hover .od-nav__label", css_comp)
        self.assertIn(".od-nav__link.active .od-nav__label", css_comp)

        # 3. Drive list CSS columns in vault.css (alias: 04_drive.css)
        css_drive_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "vault.css")
        if not os.path.exists(css_drive_path):
            css_drive_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "04_drive.css")
        with open(css_drive_path, "r", encoding="utf-8") as f:
            css_drive = f.read()
        self.assertIn("minmax(180px, 1fr) 100px 90px 160px 80px", css_drive)
        self.assertNotIn("24px 1fr 100px", css_drive)

        # 4. Dashboard header order: date-display appears before dashboardGreeting
        date_pos = html.find('class="date-display"')
        greeting_pos = html.find('id="dashboardGreeting"')
        self.assertTrue(date_pos != -1 and greeting_pos != -1)
        self.assertLess(date_pos, greeting_pos, "date-display must precede dashboardGreeting so date/time stays anchored fixed on left")

    def test_color_schema_and_navigation_shortcuts(self):
        """Verify Arena options are red, Drive upload is transparent with yellow text, and shortcuts are configured."""
        # 1. Arena options are red (arena.css / 03_arena.css)
        css_arena_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "arena.css")
        if not os.path.exists(css_arena_path):
            css_arena_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "03_arena.css")
        with open(css_arena_path, "r", encoding="utf-8") as f:
            css_arena = f.read()
        self.assertIn(".arena-header", css_arena)
        self.assertIn("border-bottom: 1px solid #ef4444;", css_arena)
        self.assertIn(".timer-preset-btn.active", css_arena)
        self.assertIn(".zm-duration-btn.active", css_arena)
        self.assertIn(".zm-start-btn", css_arena)
        self.assertIn("background: #ef4444 !important;", css_arena)

        # 2. Drive/Vault upload button has no background color and text is in yellow (vault.css / 04_drive.css)
        css_drive_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "vault.css")
        if not os.path.exists(css_drive_path):
            css_drive_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "04_drive.css")
        with open(css_drive_path, "r", encoding="utf-8") as f:
            css_drive = f.read()
        self.assertIn(".drive-btn-primary", css_drive)
        self.assertIn("background: transparent !important;", css_drive)
        self.assertIn("color: #facc15 !important;", css_drive)

        # 3. Shortcuts in global-timer.js
        js_timer_path = os.path.join(settings.BASE_DIR, "frontend", "static", "js", "global-timer.js")
        if not os.path.exists(js_timer_path):
            js_timer_path = os.path.join(settings.BASE_DIR, "frontend", "static", "js", "global_timer.js")
        with open(js_timer_path, "r", encoding="utf-8") as f:
            js_timer = f.read()
        self.assertIn("toggleHelpModal", js_timer)
        self.assertIn("window.location.href = '/'", js_timer)
        self.assertTrue("window.location.href = '/analytics'" in js_timer or "window.location.href = '/profile'" in js_timer)
        self.assertIn("window.location.href = '/arena'", js_timer)
        self.assertTrue("window.location.href = '/drive'" in js_timer or "window.location.href = '/vault'" in js_timer)

        # 4. Shortcuts placed in help/reference page
        resp_ref = self.client.get("/reference")
        html_ref = resp_ref.data.decode()
        self.assertIn("Navigate: Dashboard", html_ref)
        self.assertIn("Navigate: Profile", html_ref)
        self.assertIn("Navigate: Arena", html_ref)
        self.assertIn("Navigate: Drive", html_ref)
        self.assertIn("Toggle Help &amp; Shortcuts Window", html_ref)
        self.assertIn("Coder Levels &amp; XP Progression Matrix", html_ref)

        # 5. Website pages keep minimal aesthetic: no clutter/mention of help window on dashboard
        resp_dash = self.client.get("/")
        html_dash = resp_dash.data.decode()
        self.assertNotIn("Press ? for help", html_dash)
        self.assertNotIn("Shortcuts:", html_dash)

    def test_docked_subnav_bars_across_all_four_pages(self):
        """Verify each of the 4 core pages features a docked primary bar with its themed bottom border."""
        # 1. Dashboard: .kiosk-header with green line
        resp_dash = self.client.get("/")
        self.assertEqual(resp_dash.status_code, 200)
        html_dash = resp_dash.data.decode()
        self.assertIn("kiosk-header", html_dash)
        css_dash_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "dashboard.css")
        if not os.path.exists(css_dash_path):
            css_dash_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "02_dashboard.css")
        with open(css_dash_path, "r", encoding="utf-8") as f:
            css_dash = f.read()
        self.assertIn(".kiosk-header", css_dash)
        self.assertIn("border-bottom: 1px solid var(--ok);", css_dash)

        # 2. Profile: .profile-hero-card with blue line
        resp_profile = self.client.get("/profile")
        self.assertEqual(resp_profile.status_code, 200)
        html_profile = resp_profile.data.decode()
        self.assertIn("profile-hero-card", html_profile)
        self.assertIn("hero-right-strip", html_profile)
        css_prof_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "profile.css")
        if not os.path.exists(css_prof_path):
            css_prof_path = css_dash_path
        with open(css_prof_path, "r", encoding="utf-8") as f:
            css_prof = f.read()
        self.assertIn(".profile-hero-card", css_prof)
        self.assertIn("border-bottom: 1px solid #3b82f6", css_prof)

        # 3. Arena: .arena-header with red line
        resp_arena = self.client.get("/arena")
        self.assertEqual(resp_arena.status_code, 200)
        html_arena = resp_arena.data.decode()
        self.assertIn("arena-header", html_arena)
        css_arena_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "arena.css")
        if not os.path.exists(css_arena_path):
            css_arena_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "03_arena.css")
        with open(css_arena_path, "r", encoding="utf-8") as f:
            css_arena = f.read()
        self.assertIn(".arena-header", css_arena)
        self.assertIn("border-bottom: 1px solid #ef4444;", css_arena)

        # 4. Drive / Vault: .drive-header-bar with yellow line
        resp_drive = self.client.get("/drive")
        self.assertEqual(resp_drive.status_code, 200)
        html_drive = resp_drive.data.decode()
        self.assertIn("drive-header-bar", html_drive)
        css_drive_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "vault.css")
        if not os.path.exists(css_drive_path):
            css_drive_path = os.path.join(settings.BASE_DIR, "frontend", "static", "css", "modules", "04_drive.css")
        with open(css_drive_path, "r", encoding="utf-8") as f:
            css_drive = f.read()
        self.assertIn(".drive-header-bar", css_drive)
        self.assertIn("border-bottom: 1px solid #eab308;", css_drive)

    def test_ritual_api_and_persistent_streak(self):
        """Verify Daily Ritual server-side persistence, API lifecycle, and streak calculation."""
        # 1. GET /api/v1/ritual returns valid status and non-negative streak
        resp = self.client.get("/api/v1/ritual")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "success")
        self.assertIn("date", data)
        self.assertIn("commitments", data)
        self.assertIn("streak", data)
        self.assertIsInstance(data["streak"], int)
        self.assertGreaterEqual(data["streak"], 0)
        self.assertTrue(data["history"].get("2026-09-27"))

        # 2. Test streak calculation with isolated test dates (2099-01-01 and 2099-01-02)
        d1 = "2099-01-01"
        d2 = "2099-01-02"
        try:
            p1 = self.client.post("/api/v1/ritual", json={
                "date": d1,
                "math": True,
                "prob": True,
                "cp": True,
                "course": True
            })
            self.assertEqual(p1.status_code, 200)
            self.assertEqual(p1.get_json()["streak"], 1)

            p2 = self.client.post("/api/v1/ritual", json={
                "date": d2,
                "math": True,
                "prob": True,
                "cp": True,
                "course": True
            })
            self.assertEqual(p2.status_code, 200)
            post_data = p2.get_json()
            self.assertTrue(post_data["completed"])
            self.assertEqual(post_data["count"], 4)
            # Streak should now be 2 days (d1 + d2)
            self.assertEqual(post_data["streak"], 2)

            # 3. Incomplete day resets completion
            reset_resp = self.client.post("/api/v1/ritual", json={
                "date": d2,
                "math": False,
                "prob": False,
                "cp": False,
                "course": False
            })
            self.assertEqual(reset_resp.status_code, 200)
            reset_data = reset_resp.get_json()
            self.assertFalse(reset_data["completed"])
            self.assertEqual(reset_data["count"], 0)
        finally:
            # Clean up the isolated test dates from database
            with db_conn() as conn:
                conn.cursor().execute("DELETE FROM ritual_history WHERE date IN (?, ?)", (d1, d2))
                conn.commit()

    def test_completed_deadlines_120_day_retention(self):
        """Verify that completed events stay in the completed list for 120 days and filter out after."""
        from datetime import datetime, timedelta
        from backend.services.db import db_load_deadlines, db_save_deadlines, db_toggle_deadline, is_deadline_within_retention
        from backend.services.config import load_deadlines

        now = datetime.now(settings.IST)

        # 1. Retention helper logic verification
        recent_iso = (now - timedelta(days=20)).isoformat()
        old_iso = (now - timedelta(days=125)).isoformat()
        self.assertTrue(is_deadline_within_retention(recent_iso, None, retention_days=120))
        self.assertFalse(is_deadline_within_retention(old_iso, None, retention_days=120))

        # 2. Add test events: active, recent completed, and expired completed (>120d)
        orig_deadlines = db_load_deadlines(max_completed_age_days=None)
        test_items = [
            {"id": "dl-ret-active", "title": "Active Event", "course": "CSC-201", "due_date": (now + timedelta(days=3)).isoformat(), "completed": False, "completed_at": None},
            {"id": "dl-ret-recent", "title": "Recent Event", "course": "CSC-201", "due_date": (now - timedelta(days=30)).isoformat(), "completed": True, "completed_at": (now - timedelta(days=30)).isoformat()},
            {"id": "dl-ret-expired", "title": "Expired Event", "course": "CSC-201", "due_date": (now - timedelta(days=130)).isoformat(), "completed": True, "completed_at": (now - timedelta(days=130)).isoformat()},
        ]
        db_save_deadlines(test_items)

        try:
            # 3. Default load filters out expired (>120 days)
            loaded_default = load_deadlines(max_completed_age_days=120)
            loaded_ids = [d["id"] for d in loaded_default]
            self.assertIn("dl-ret-active", loaded_ids)
            self.assertIn("dl-ret-recent", loaded_ids)
            self.assertNotIn("dl-ret-expired", loaded_ids)

            # 4. API GET /api/deadlines respects 120-day default
            api_resp = self.client.get("/api/deadlines")
            self.assertEqual(api_resp.status_code, 200)
            api_ids = [d["id"] for d in api_resp.get_json()]
            self.assertIn("dl-ret-active", api_ids)
            self.assertIn("dl-ret-recent", api_ids)
            self.assertNotIn("dl-ret-expired", api_ids)

            # 5. API GET /api/deadlines?all=true returns all including expired
            api_all_resp = self.client.get("/api/deadlines?all=true")
            self.assertEqual(api_all_resp.status_code, 200)
            api_all_ids = [d["id"] for d in api_all_resp.get_json()]
            self.assertIn("dl-ret-expired", api_all_ids)

            # 6. Toggling an active event sets completed_at to now
            toggled = db_toggle_deadline("dl-ret-active")
            self.assertIsNotNone(toggled)
            self.assertTrue(toggled["completed"])
            self.assertIsNotNone(toggled["completed_at"])
            # Toggling back clears completed_at
            untoggled = db_toggle_deadline("dl-ret-active")
            self.assertFalse(untoggled["completed"])
            self.assertIsNone(untoggled["completed_at"])
        finally:
            # Restore original deadlines
            db_save_deadlines(orig_deadlines)

    def test_db_conn_closing_and_rapid_async_refresh_cf(self):
        """Verify that opening N db connections closes them properly without leak and rapid /api/refresh-cf returns 202."""
        from backend.services.db import db_conn
        import time

        # 1. Test opening N connections consecutively; verify no SQLite lock or leaked connection errors
        for i in range(30):
            with db_conn() as conn:
                res = conn.execute("SELECT 1 as val").fetchone()
                self.assertEqual(res["val"], 1)

        # 2. Test rapid concurrent/repeated POST /api/refresh-cf calls return 202 without blocking
        t0 = time.time()
        r1 = self.client.post("/api/refresh-cf")
        r2 = self.client.post("/api/refresh-cf")
        elapsed = time.time() - t0

        self.assertEqual(r1.status_code, 202)
        self.assertEqual(r1.get_json(), {"status": "accepted"})
        self.assertEqual(r2.status_code, 202)
        self.assertEqual(r2.get_json(), {"status": "accepted"})
        # Should return asynchronously in under 1 second rather than blocking for 2-30s
        self.assertLess(elapsed, 1.0)

    def test_watcher_lifecycle_and_retry_session(self):
        """Verify watchers lifecycle registry, session retry backoff, and no thread spawn in create_app."""
        from backend.services.watchers import start_watchers, stop_watchers, are_watchers_running
        from backend.services.codeforces import get_cf_session
        from backend.factory import create_app

        # 1. create_app should be import-safe and NOT automatically start watchers
        stop_watchers()
        self.assertFalse(are_watchers_running())
        test_app = create_app()
        self.assertIsNotNone(test_app)
        self.assertFalse(are_watchers_running())

        # 2. CF session with retries & backoff
        s = get_cf_session()
        self.assertIsNotNone(s)
        self.assertIn("https://", s.adapters)
        adapter = s.adapters["https://"]
        self.assertEqual(adapter.max_retries.total, 3)
        self.assertEqual(adapter.max_retries.backoff_factor, 1)
        self.assertIn(429, adapter.max_retries.status_forcelist)

        # 3. Explicit watcher start/stop & double-start protection
        start_watchers()
        self.assertTrue(are_watchers_running())
        # Second call does not error or re-spawn
        start_watchers()
        self.assertTrue(are_watchers_running())
        # Clean shutdown
        stop_watchers()
        self.assertFalse(are_watchers_running())

        # 4. Service file should not duplicate --preload
        service_file = os.path.join(settings.BASE_DIR, "omnidash.service")
        with open(service_file, "r", encoding="utf-8") as f:
            svc_content = f.read()
        self.assertNotIn("--preload", svc_content)
        self.assertIn("gunicorn -c gunicorn.conf.py wsgi:app", svc_content)

    def test_shared_utilities_io_timeutil_cache(self):
        """Verify atomic JSON IO, corrupt fallback, time utilities, and TTLCache."""
        import tempfile
        from backend.core.io import atomic_write_json, safe_read_json
        from backend.core.timeutil import IST, now_ist, format_duration
        from backend.core.cache import TTLCache

        # 1. atomic_write_json + safe_read_json
        with tempfile.TemporaryDirectory() as td:
            fpath = os.path.join(td, "test.json")
            data = {"key": "val", "num": 42}
            self.assertTrue(atomic_write_json(fpath, data))
            loaded = safe_read_json(fpath)
            self.assertEqual(loaded, data)

            # Corrupt file test: write invalid JSON; confirm safe_read_json logs and returns default
            with open(fpath, "w", encoding="utf-8") as f:
                f.write("{corrupt json: not valid at all!!")
            fallback = safe_read_json(fpath, default={"fallback": True})
            self.assertEqual(fallback, {"fallback": True})

        # 2. timeutil
        self.assertEqual(IST.utcoffset(None).total_seconds(), 5.5 * 3600)
        self.assertIsNotNone(now_ist())
        self.assertEqual(format_duration(3660), "1h 1m")
        self.assertEqual(format_duration(86400), "1d")

        # 3. TTLCache
        c = TTLCache(default_ttl=0.1)
        c.set("k1", "v1")
        self.assertEqual(c.get("k1"), "v1")
        self.assertTrue(c.is_valid("k1"))
        import time
        time.sleep(0.15)
        self.assertIsNone(c.get("k1"))
        self.assertFalse(c.is_valid("k1"))

    def test_api_layer_split_validation_and_ratelimit(self):
        """Verify API modular blueprint split, dual /api and /api/v1 routing, validation, and rate limiting."""
        # 1. Test dual prefix parity
        r_api = self.client.get("/api/status").get_json()
        r_v1 = self.client.get("/api/v1/status").get_json()
        self.assertEqual(r_api["service"], r_v1["service"])
        self.assertEqual(r_api["status"], "healthy")

        # 2. Test Puzzles ETag 304 handling
        p_resp = self.client.get("/api/puzzles")
        self.assertEqual(p_resp.status_code, 200)
        etag = p_resp.headers.get("ETag")
        self.assertIsNotNone(etag)
        p_304 = self.client.get("/api/puzzles", headers={"If-None-Match": etag})
        self.assertEqual(p_304.status_code, 304)

        # 3. Test request validation 400 responses
        # Deadlines invalid due date
        d_bad = self.client.post("/api/deadlines", json={"title": "Test", "course": "CS", "due_date": "not-a-date"})
        self.assertEqual(d_bad.status_code, 400)
        self.assertEqual(d_bad.get_json()["status"], "error")

        # Timer invalid duration
        t_bad = self.client.post("/api/timer/sessions", json={"label": "Bad", "duration_ms": -500})
        self.assertEqual(t_bad.status_code, 400)
        self.assertEqual(t_bad.get_json()["status"], "error")

        # Typing empty code
        tp_bad = self.client.post("/api/typing", json={"title": "Empty", "category": "math", "code": ""})
        self.assertEqual(tp_bad.status_code, 400)
        self.assertEqual(tp_bad.get_json()["status"], "error")

        # 4. Test in-memory rate limiter logic
        from api.v1.schemas import InMemoryRateLimiter
        limiter = InMemoryRateLimiter(max_requests=3, window_seconds=10.0)
        self.assertTrue(limiter.is_allowed("1.2.3.4"))
        self.assertTrue(limiter.is_allowed("1.2.3.4"))
        self.assertTrue(limiter.is_allowed("1.2.3.4"))
        self.assertFalse(limiter.is_allowed("1.2.3.4"))
        self.assertTrue(limiter.is_allowed("5.6.7.8"))

    def test_sqlite_single_source_of_truth_and_migrations(self):
        """Verify SQLite schema versioning, WAL checkpoint, and single source of truth."""
        from backend.services.db import db_conn, db_checkpoint
        from backend.services.config import load_courses, save_courses

        # 1. PRAGMA user_version >= 1
        with db_conn() as conn:
            v = conn.execute("PRAGMA user_version;").fetchone()[0]
            self.assertGreaterEqual(v, 1)

        # 2. WAL checkpoint works
        self.assertTrue(db_checkpoint())

        # 3. Courses single source of truth: updates persist in SQLite
        orig = load_courses()
        try:
            test_courses = dict(orig)
            test_courses["TEST-101"] = {"name": "Test Course", "url": "https://example.com/test"}
            self.assertTrue(save_courses(test_courses))
            loaded = load_courses()
            self.assertIn("TEST-101", loaded)
            self.assertEqual(loaded["TEST-101"]["name"], "Test Course")
        finally:
            save_courses(orig)

    def test_frontend_utils_foundation_assets(self):
        """Verify frontend utils/ foundation files (api, storage, dom, time, bus, keys) exist and are served."""
        utils = ["api.js", "storage.js", "dom.js", "time.js", "bus.js", "keys.js"]
        for u in utils:
            resp = self.client.get(f"/static/js/utils/{u}")
            self.assertEqual(resp.status_code, 200, f"Failed to load /static/js/utils/{u}")
            self.assertTrue(len(resp.data) > 0)

        # Verify all core pages include utils via head_meta
        for path in ["/", "/arena", "/drive", "/profile"]:
            html = self.client.get(path).data.decode()
            self.assertIn("/static/js/utils/api.js", html)
            self.assertIn("/static/js/utils/storage.js", html)
            self.assertIn("/static/js/utils/dom.js", html)

    def test_command_palette_markup_and_assets(self):
        """Verify command palette partial, static JS asset, and kbd nav integration across views."""
        resp = self.client.get("/static/js/modules/command-palette.js")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("window.commandPalette", resp.get_data(as_text=True))

        for path in ["/", "/profile", "/arena", "/drive", "/reference"]:
            html = self.client.get(path).data.decode()
            self.assertIn('id="commandPaletteOverlay"', html)
            self.assertIn('id="commandPaletteInput"', html)
            self.assertIn('id="commandPaletteResults"', html)
            self.assertIn('id="navPaletteBtn"', html)
            self.assertIn("Ctrl+K", html)

    def test_timer_summary_api_and_heatmap(self):
        """Verify /api/timer/summary and /api/v1/timer/summary return 365d aggregated data and profile renders heatmap."""
        # 1. API endpoint returns valid summary object
        resp = self.client.get("/api/timer/summary?range=365d")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data.get("status"), "ok")
        summary = data.get("summary", {})
        self.assertEqual(summary.get("range"), "365d")
        self.assertIsInstance(summary.get("days"), list)
        self.assertEqual(len(summary.get("days")), 365)
        self.assertIn("total_minutes", summary)
        self.assertIn("total_hours", summary)
        self.assertIn("streak_days", summary)
        self.assertIn("this_week_minutes", summary)

        # 2. Add session and verify cache invalidation updates summary
        initial_mins = summary.get("total_minutes", 0)
        self.client.post("/api/timer/sessions", json={"label": "Heatmap Focus Sprint", "duration_ms": 3000000})
        resp2 = self.client.get("/api/v1/timer/summary")
        self.assertEqual(resp2.status_code, 200)
        summary2 = resp2.get_json().get("summary", {})
        self.assertGreaterEqual(summary2.get("total_minutes", 0), initial_mins + 50.0)

        # 3. Profile page renders focus heatmap container and script
        resp_prof = self.client.get("/profile")
        self.assertEqual(resp_prof.status_code, 200)
        html_prof = resp_prof.data.decode()
        self.assertIn('id="focusHeatmapSection"', html_prof)
        self.assertIn('id="focusHeatmapGrid"', html_prof)
        self.assertIn('id="heatmapScrollWrap"', html_prof)
        self.assertIn('src="/static/js/modules/focus-heatmap.js', html_prof)

    def test_spaced_repetition_puzzle_review_queue_and_api(self):
        """Verify SM-2 spaced repetition queue API and arena template controls (Mission 13)."""
        # 1. API: GET /api/puzzles/reviews and POST /api/puzzles/reviews
        resp = self.client.get("/api/puzzles/reviews")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json().get("status"), "ok")

        test_reviews = {
            "p1": {"ease": 2.5, "interval": 1, "reps": 1, "dueDate": "2026-10-16", "lastReviewed": "2026-10-15"},
            "p2": {"ease": 2.65, "interval": 6, "reps": 2, "dueDate": "2026-10-21", "lastReviewed": "2026-10-15"},
        }
        post_resp = self.client.post("/api/puzzles/reviews", json={"reviews": test_reviews})
        self.assertEqual(post_resp.status_code, 200)
        self.assertEqual(post_resp.get_json().get("reviews"), test_reviews)

        # 2. Verify persistence on subsequent GET
        get_resp2 = self.client.get("/api/puzzles/reviews")
        self.assertEqual(get_resp2.status_code, 200)
        self.assertEqual(get_resp2.get_json().get("reviews").get("p1", {}).get("interval"), 1)

        # 3. Verify storage migration map has puzzle_reviews
        storage_js_path = os.path.join(settings.BASE_DIR, "frontend", "static", "js", "utils", "storage.js")
        with open(storage_js_path, "r", encoding="utf-8") as f:
            storage_js = f.read()
        self.assertIn("'puzzle_reviews': 'omnidash:puzzle_reviews'", storage_js)

        # 4. Verify arena template renders review toggle and SM-2 recall rating buttons
        arena_resp = self.client.get("/arena")
        self.assertEqual(arena_resp.status_code, 200)
        arena_html = arena_resp.data.decode()
        self.assertIn('id="reviewModeToggleBtn"', arena_html)
        self.assertIn('id="dueReviewBadge"', arena_html)
        self.assertIn('id="solutionRatingStrip"', arena_html)
        self.assertIn("ratePuzzle(1)", arena_html)
        self.assertIn("ratePuzzle(3)", arena_html)
        self.assertIn("ratePuzzle(4)", arena_html)
        self.assertIn("ratePuzzle(5)", arena_html)

    def test_interview_gauntlet_markup_and_engine(self):
        """Verify Interview Gauntlet navigation, view screens, and static JS engine (Mission 14)."""
        # 1. Static asset loads correctly
        js_resp = self.client.get("/static/js/modules/arena-gauntlet.js")
        self.assertEqual(js_resp.status_code, 200)
        js_code = js_resp.data.decode()
        self.assertIn("startGauntlet", js_code)
        self.assertIn("copyGauntletShareString", js_code)

        # 2. Arena page markup contains Gauntlet tab and stage screens
        arena_resp = self.client.get("/arena")
        self.assertEqual(arena_resp.status_code, 200)
        html = arena_resp.data.decode()
        self.assertIn('id="tabBtnGauntlet"', html)
        self.assertIn('id="gauntlet-view"', html)
        self.assertIn('id="gauntletStageTracker"', html)
        self.assertIn('id="gauntletScreenReady"', html)
        self.assertIn('id="gauntletScreenStage1"', html)
        self.assertIn('id="gauntletScreenStage2"', html)
        self.assertIn('id="gauntletScreenStage3"', html)
        self.assertIn('id="gauntletScreenResults"', html)
        self.assertIn('src="/static/js/modules/arena-gauntlet.js', html)

    def test_full_text_search_api_and_indexing(self):
        """Verify SQLite FTS5 search indexing, query ranking, and markup integration (Mission 15)."""
        # 1. Empty query returns empty results
        empty_resp = self.client.get("/api/search")
        self.assertEqual(empty_resp.status_code, 200)
        self.assertEqual(len(empty_resp.get_json().get("results", [])), 0)

        # 2. Trigger reindex
        reindex_resp = self.client.post("/api/search/reindex")
        self.assertEqual(reindex_resp.status_code, 200)
        stats = reindex_resp.get_json().get("stats", {})
        self.assertIn("vault_indexed", stats)
        self.assertIn("puzzles_indexed", stats)

        # 3. Query with match returns ranked results with snippet highlighting
        search_resp = self.client.get("/api/search?q=probability")
        self.assertEqual(search_resp.status_code, 200)
        res_data = search_resp.get_json()
        self.assertEqual(res_data.get("status"), "ok")
        results = res_data.get("results", [])
        self.assertGreater(len(results), 0)
        first = results[0]
        self.assertIn("path", first)
        self.assertIn("title", first)
        self.assertIn("scope", first)
        self.assertIn("snippet", first)
        self.assertIn("<mark>", first["snippet"])

        # 4. Scoped query limits results to requested scope
        vault_resp = self.client.get("/api/search?q=roadmap&scope=vault")
        self.assertEqual(vault_resp.status_code, 200)
        for r in vault_resp.get_json().get("results", []):
            self.assertEqual(r["scope"], "vault")

        # 5. Fault tolerance: Special characters and unbalanced quotes degrade gracefully
        weird_resp = self.client.get('/api/search?q="unclosed+quotes*&^%$#')
        self.assertEqual(weird_resp.status_code, 200)
        self.assertEqual(weird_resp.get_json().get("status"), "ok")

        # 6. Verify drive/vault template contains FTS results container
        drive_resp = self.client.get("/drive")
        self.assertEqual(drive_resp.status_code, 200)
        drive_html = drive_resp.data.decode()
        self.assertIn('id="driveFtsSection"', drive_html)
        self.assertIn('id="driveFtsGrid"', drive_html)

    def test_pwa_offline_shell_and_fonts(self):
        """Verify Mission 16 PWA shell, manifest, Service Worker headers, and self-hosted fonts."""
        # 1. Manifest endpoint
        man_resp = self.client.get("/manifest.json")
        self.assertEqual(man_resp.status_code, 200)
        man_data = man_resp.get_json()
        self.assertEqual(man_data.get("short_name"), "OmniDash")
        self.assertEqual(man_data.get("display"), "standalone")
        self.assertEqual(man_data.get("theme_color"), "#0a0c0a")

        # 2. Service Worker endpoint with root scoping header
        sw_resp = self.client.get("/sw.js")
        self.assertEqual(sw_resp.status_code, 200)
        self.assertEqual(sw_resp.headers.get("Service-Worker-Allowed"), "/")
        sw_content = sw_resp.data.decode("utf-8")
        self.assertIn("CACHE_NAME", sw_content)
        self.assertIn("SHELL_URLS", sw_content)
        self.assertIn("caches.match", sw_content)

        # 3. Offline font CSS and static asset delivery
        fonts_css_resp = self.client.get("/static/fonts/fonts.css")
        self.assertEqual(fonts_css_resp.status_code, 200)
        fonts_css = fonts_css_resp.data.decode("utf-8")
        self.assertIn("JetBrains Mono", fonts_css)
        self.assertIn("/static/fonts/jetbrains-mono-400.woff2", fonts_css)

        font_binary_resp = self.client.get("/static/fonts/jetbrains-mono-400.woff2")
        self.assertEqual(font_binary_resp.status_code, 200)
        self.assertGreater(len(font_binary_resp.data), 1000)

        # 4. Zero external Google Font CDN dependencies in app templates
        home_resp = self.client.get("/")
        self.assertEqual(home_resp.status_code, 200)
        home_html = home_resp.data.decode("utf-8")
        self.assertNotIn("fonts.googleapis.com", home_html)
        self.assertNotIn("fonts.gstatic.com", home_html)
        self.assertIn('/manifest.json', home_html)
        self.assertIn('/static/fonts/fonts.css', home_html)
        self.assertIn("navigator.serviceWorker.register", home_html)

        # 5. Reference page PWA install affordance
        ref_resp = self.client.get("/reference")
        self.assertEqual(ref_resp.status_code, 200)
        ref_html = ref_resp.data.decode("utf-8")
        self.assertIn('id="pwa-install"', ref_html)
        self.assertIn('id="pwa-install-btn"', ref_html)
        self.assertIn('id="pwa-status-text"', ref_html)

    def test_push_notifications_ntfy_service_and_hooks(self):
        """Verify Mission 17 push notifications via ntfy, category gating, and deduplication."""
        from unittest.mock import patch
        from datetime import datetime, timedelta
        import time
        from backend.core.config import settings
        from backend.core.timeutil import IST
        from backend.services.notify import (
            is_notify_enabled,
            send_notification,
            notify_deadline_if_due,
            notify_contest_if_soon,
            notify_cf_solve,
            check_contests,
            reset_dedupe_cache,
        )

        reset_dedupe_cache()

        # 1. Unset topic -> no-op, returns False immediately
        orig_topic = settings.NTFY_TOPIC
        orig_enabled = settings.NOTIFY_ENABLED
        try:
            settings.NTFY_TOPIC = ""
            self.assertFalse(is_notify_enabled())
            self.assertFalse(send_notification("Test", "No topic"))

            # 2. Enabled with topic
            settings.NTFY_TOPIC = "omnidash_test_alerts"
            settings.NOTIFY_ENABLED = True
            self.assertTrue(is_notify_enabled())

            # Category toggles
            orig_dl = settings.NOTIFY_DEADLINES
            orig_cf_notify = settings.NOTIFY_CF_SOLVES
            settings.NOTIFY_DEADLINES = False
            self.assertFalse(is_notify_enabled("deadlines"))
            settings.NOTIFY_DEADLINES = orig_dl
            settings.NOTIFY_CF_SOLVES = False

            # 3. Non-blocking dispatch and payload verification
            with patch("requests.post") as mock_post:
                mock_post.return_value.status_code = 200
                sent = send_notification(
                    title="Deadline Test",
                    message="Calculus assignment",
                    category="deadlines",
                    priority=4,
                    tags=["calendar"],
                    click_url="https://example.com/due",
                    dedupe_key="test_key_1",
                )
                self.assertTrue(sent)
                time.sleep(0.05)  # brief wait for daemon thread
                mock_post.assert_called_once()
                args, kwargs = mock_post.call_args
                self.assertIn("omnidash_test_alerts", args[0])
                self.assertEqual(kwargs["headers"]["Title"], "Deadline Test")
                self.assertEqual(kwargs["headers"]["Priority"], "4")
                self.assertEqual(kwargs["headers"]["Tags"], "calendar")
                self.assertEqual(kwargs["headers"]["Click"], "https://example.com/due")

                # 4. De-duplication: Sending same key again must return False and not re-dispatch
                mock_post.reset_mock()
                sent_dup = send_notification(
                    title="Deadline Test",
                    message="Calculus assignment",
                    category="deadlines",
                    dedupe_key="test_key_1",
                )
                self.assertFalse(sent_dup)
                time.sleep(0.05)
                mock_post.assert_not_called()

            # 5. Deadline trigger: <24h triggers, >24h or completed does not
            with patch("requests.post") as mock_post:
                mock_post.return_value.status_code = 200

                # Completed deadline -> no notification
                comp_dl = {"id": "dl-comp", "title": "Done", "due_date": "2026-10-15 18:00", "completed": True}
                self.assertFalse(notify_deadline_if_due(comp_dl))

                # Due in 5 hours -> triggers
                now_ist = datetime.now(IST)
                due_soon = (now_ist + timedelta(hours=5)).strftime("%Y-%m-%d %H:%M")
                active_dl = {"id": "dl-active-1", "title": "Math Quiz", "course": "MATH201", "due_date": due_soon, "completed": False}
                self.assertTrue(notify_deadline_if_due(active_dl))

                # Due in 4 days -> does not trigger
                due_later = (now_ist + timedelta(days=4)).strftime("%Y-%m-%d %H:%M")
                far_dl = {"id": "dl-far", "title": "Term Paper", "course": "CS301", "due_date": due_later, "completed": False}
                self.assertFalse(notify_deadline_if_due(far_dl))

            # 6. Contest trigger: starts in <1h triggers, >1h does not
            with patch("requests.post") as mock_post:
                mock_post.return_value.status_code = 200
                now_sec = time.time()
                soon_contest = {
                    "platform": "Codeforces",
                    "name": "Div. 2 Round #999",
                    "start_epoch": int(now_sec + 1800),  # 30 mins
                    "start_time_ist": "08:00 PM IST",
                    "duration_str": "2h",
                    "url": "https://codeforces.com/contest/999",
                }
                far_contest = {
                    "platform": "AtCoder",
                    "name": "ABC 350",
                    "start_epoch": int(now_sec + 7200),  # 2 hours
                    "start_time_ist": "10:00 PM IST",
                    "duration_str": "1h 40m",
                    "url": "https://atcoder.jp/contests/abc350",
                }
                self.assertTrue(notify_contest_if_soon(soon_contest))
                self.assertFalse(notify_contest_if_soon(far_contest))

                # Bulk check returns count of notified contests
                reset_dedupe_cache()
                count = check_contests([soon_contest, far_contest])
                self.assertEqual(count, 1)

            # 7. Codeforces solve trigger
            settings.NOTIFY_CF_SOLVES = True
            with patch("requests.post") as mock_post:
                mock_post.return_value.status_code = 200
                solve_item = {
                    "id": "1999_C",
                    "name": "Showering",
                    "rating": 1000,
                    "tags": ["greedy", "math"],
                    "time": "15 Oct, 03:00 PM",
                    "url": "https://codeforces.com/contest/1999/problem/C",
                }
                self.assertTrue(notify_cf_solve(solve_item))
                # Second call deduplicates
                self.assertFalse(notify_cf_solve(solve_item))

        finally:
            settings.NTFY_TOPIC = orig_topic
            settings.NOTIFY_ENABLED = orig_enabled
            settings.NOTIFY_CF_SOLVES = orig_cf_notify
            reset_dedupe_cache()


if __name__ == "__main__":
    unittest.main()






