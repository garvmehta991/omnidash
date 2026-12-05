"""
Unit & Integration Tests for Mental Math Persistent Mastery Engine in Arena.
"""

import unittest
from backend.factory import create_app
from backend.services.math import (
    load_math_mastery,
    save_math_mastery,
    reset_math_mode_lap,
    UNIVERSE_SIZES,
)


class TestMathMasteryEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()

    def test_universe_sizes(self):
        """Verify mathematical universe combinatorial sizes."""
        self.assertEqual(UNIVERSE_SIZES["easy"], 64)
        self.assertEqual(UNIVERSE_SIZES["tables12"], 121)
        self.assertEqual(UNIVERSE_SIZES["zetamac_mul"], 1089)
        self.assertEqual(UNIVERSE_SIZES["zetamac_div"], 1089)
        self.assertEqual(UNIVERSE_SIZES["zetamac_add"], 9801)
        self.assertEqual(UNIVERSE_SIZES["zetamac_sub"], 9801)

    def test_api_math_mastery_get_and_post(self):
        """Verify /api/v1/math/mastery lifecycle."""
        # 1. GET initial state
        resp = self.client.get("/api/v1/math/mastery")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertIn("easy", data["mastery"]["modes"])
        self.assertIn("zetamac_mul", data["mastery"]["modes"])

        # 2. POST update to mark problems as mastered
        payload = {
            "activeMode": "easy",
            "modes": {
                "easy": {
                    "mastered": {
                        "mul_7_8": {"time": 1.2, "date": 1729000000},
                        "mul_9_6": {"time": 1.4, "date": 1729000000},
                    }
                }
            }
        }
        post_resp = self.client.post("/api/v1/math/mastery", json=payload)
        self.assertEqual(post_resp.status_code, 200)
        post_data = post_resp.get_json()
        self.assertEqual(post_data["status"], "ok")
        self.assertIn("mul_7_8", post_data["mastery"]["modes"]["easy"]["mastered"])
        self.assertIn("mul_9_6", post_data["mastery"]["modes"]["easy"]["mastered"])

    def test_mode_reset_lockout_enforcement(self):
        """Verify that mode reset is strictly locked until 100% complete."""
        # Attempt reset on partially completed mode (should fail with 400)
        resp_fail = self.client.post("/api/v1/math/reset", json={"mode": "easy"})
        self.assertEqual(resp_fail.status_code, 400)
        fail_data = resp_fail.get_json()
        self.assertEqual(fail_data["status"], "error")
        self.assertIn("locked", fail_data["message"].lower())

        # Simulate 100% completion (all 64 problems in easy mode)
        full_easy_mastered = {f"mul_{a}_{b}": {"time": 1.1} for a in range(2, 10) for b in range(2, 10)}
        self.assertEqual(len(full_easy_mastered), 64)

        save_math_mastery({
            "activeMode": "easy",
            "modes": {
                "easy": {
                    "lap": 1,
                    "mastered": full_easy_mastered
                }
            }
        })

        # Now reset should succeed and increment to Lap 2
        resp_ok = self.client.post("/api/v1/math/reset", json={"mode": "easy"})
        self.assertEqual(resp_ok.status_code, 200)
        ok_data = resp_ok.get_json()
        self.assertEqual(ok_data["status"], "ok")
        self.assertEqual(ok_data["mastery"]["modes"]["easy"]["lap"], 2)
        self.assertEqual(len(ok_data["mastery"]["modes"]["easy"]["mastered"]), 0)
        self.assertEqual(len(ok_data["mastery"]["modes"]["easy"]["lapHistory"]), 1)

    def test_arena_page_contains_mastery_and_heatmap_elements(self):
        """Verify arena.html markup contains all required mastery engine elements."""
        resp = self.client.get("/arena")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)

        # Mode selector pills
        self.assertIn("zmModePills", html)
        self.assertIn('data-mode="easy"', html)
        self.assertIn('data-mode="tables12"', html)
        self.assertIn('data-mode="zetamac_mul"', html)

        # Dashboard and progress elements
        self.assertIn("zmModeDashboard", html)
        self.assertIn("zmModeProgressFill", html)
        self.assertIn("zmRemainingNum", html)
        self.assertIn("zmLapBadge", html)

        # Heatmap
        self.assertIn("zmHeatmapCanvas", html)
        self.assertIn("zmHeatmapToggleBtn", html)
        self.assertIn("zmHeatmapDrawer", html)

        # Lockout Reset Button
        self.assertIn("zmResetModeBtn", html)

        # Official Zetamac shortcut link
        self.assertIn("https://arithmetic.zetamac.com/", html)
        self.assertIn("Official Zetamac", html)
        self.assertNotIn("↗", html)  # Must not contain external arrow icon per noise rules
