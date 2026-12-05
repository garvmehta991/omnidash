"""
OmniDash Master Audit Plan & Security Hardening Regression Test Suite
Validates:
1. Keyboard shortcut architecture & scope isolation (Alt+1..4, reader scope, collision elimination).
2. OmniReader Zen Mode interactive page jump widget.
3. Attachment path traversal prevention & vault extension containment.
4. Raw vault file serving CSP sandbox & attachment headers.
5. Course URL scheme validation (javascript: rejection).
6. DOMPurify vendoring & error escaping in vault previews.
7. OmniStore reactive store presence & header inclusion.
"""

import os
import unittest
from backend.core.config import settings
from backend.services.inbox import save_attachment_to_vault
from backend.services.vault import get_vault_dir, ALLOWED_VAULT_EXTENSIONS
from wsgi import app


class TestAuditPlanImplementation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config["TESTING"] = True
        cls.client = app.test_client()

    def test_shortcut_architecture_and_scope_isolation(self):
        """Verify navigation shortcuts require Alt modifier and single-digit keys are removed."""
        with open("frontend/static/js/timer-global.js", "r", encoding="utf-8") as f:
            js = f.read()

        # Bare single-digit navigation must NOT be registered
        self.assertNotIn("keys: ['1', 'alt+1']", js)
        self.assertNotIn("keys: ['2', 'alt+2']", js)
        self.assertNotIn("keys: ['3', 'alt+3']", js)
        self.assertNotIn("keys: ['4', 'alt+4']", js)

        # Alt+1..4 must be present
        self.assertIn("keys: ['alt+1']", js)
        self.assertIn("keys: ['alt+2']", js)
        self.assertIn("keys: ['alt+3']", js)
        self.assertIn("keys: ['alt+4']", js)

        # Ritual tray must not have bare 'r'
        self.assertNotIn("combo: 'r'", js)
        self.assertIn("keys: ['alt+r', 'alt+shift+r']", js)

        # Page cycling must have [ and ]
        self.assertIn("keys: ['[', 'alt+[']", js)
        self.assertIn("keys: [']', 'alt+]']", js)

        # Scoping in keys.js
        with open("frontend/static/js/utils/keys.js", "r", encoding="utf-8") as f:
            keys_js = f.read()
        self.assertIn("pushScope", keys_js)
        self.assertIn("popScope", keys_js)
        self.assertIn("getActiveScope", keys_js)
        self.assertIn("activeScope !== 'global'", keys_js)

        # Scoping & bracket page navigation in reader.js
        with open("frontend/static/js/reader.js", "r", encoding="utf-8") as f:
            reader_js = f.read()
        self.assertIn("pushScope('reader')", reader_js)
        self.assertIn("popScope('reader')", reader_js)
        self.assertIn("e.stopPropagation()", reader_js)
        self.assertIn("key === ']'", reader_js)
        self.assertIn("key === '['", reader_js)

    def test_zen_mode_page_jump_widget(self):
        """Verify Zen HUD markup, reader JS handlers, and CSS focus-within styles."""
        # Markup in vault.html (rendered at /drive)
        resp = self.client.get("/drive")
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode("utf-8")
        self.assertIn('id="readerZenPageWrap"', html)
        self.assertIn('id="readerZenPageBtn"', html)
        self.assertIn('id="readerZenPageInput"', html)
        self.assertIn('OmniReader.startZenPageEdit()', html)

        # Logic in reader.js
        with open("frontend/static/js/reader.js", "r", encoding="utf-8") as f:
            reader_js = f.read()
        self.assertIn("startZenPageEdit()", reader_js)
        self.assertIn("commitZenPageEdit()", reader_js)
        self.assertIn("handleZenPageInputKey(e)", reader_js)

        # CSS in reader.css
        with open("frontend/static/css/modules/reader.css", "r", encoding="utf-8") as f:
            css = f.read()
        self.assertIn(".reader-zen-page-input", css)
        self.assertIn(".reader-zen-hud:focus-within", css)

    def test_attachment_path_traversal_and_extension_hardening(self):
        """Verify inbox save_attachment_to_vault rejects directory traversal and illegal file types."""
        from backend.services.db import db_save_inbox_item
        vault_root = get_vault_dir()
        temp_src = os.path.join(vault_root, "test_temp_attachment.dat")
        with open(temp_src, "w") as f:
            f.write("payload")

        item_id = "test-item-audit-traversal"
        try:
            # 1. Illegal extension (.sh)
            item = {
                "id": item_id,
                "msg_id": "mid-audit-1",
                "subject": "Security Audit Test",
                "sender": "sec@iitr.ac.in",
                "course": "CS201",
                "status": "pending",
                "attachments": [
                    {
                        "idx": 0,
                        "filename": "evil.sh",
                        "file_path": temp_src
                    },
                    {
                        "idx": 1,
                        "filename": "../../../../etc/cron.d/malicious.txt",
                        "file_path": temp_src
                    },
                    {
                        "idx": 2,
                        "filename": "lecture_01_notes.pdf",
                        "file_path": temp_src
                    }
                ]
            }
            db_save_inbox_item(item)

            # Test 1: Illegal extension (.sh)
            ok, msg, data = save_attachment_to_vault(item_id, 0)
            self.assertFalse(ok)
            self.assertIn("not permitted in vault", msg)

            # Test 2: Path traversal filename
            ok2, msg2, data2 = save_attachment_to_vault(item_id, 1)
            # secure_filename sanitizes ../../../../etc/cron.d/malicious.txt to etc_cron.d_malicious.txt
            # If saved, it must reside safely inside vault boundaries
            if ok2:
                saved_full = os.path.realpath(os.path.join(vault_root, data2["vault_path"]))
                self.assertTrue(saved_full.startswith(os.path.realpath(vault_root) + os.sep))
                self.assertNotIn("..", data2["vault_path"])
                if os.path.exists(saved_full):
                    os.remove(saved_full)

            # Test 3: Legitimate PDF attachment
            ok3, msg3, data3 = save_attachment_to_vault(item_id, 2)
            self.assertTrue(ok3)
            self.assertIn("Saved 'lecture_01_notes.pdf' to Vault", msg3)
            saved_path = os.path.join(vault_root, data3["vault_path"])
            self.assertTrue(os.path.exists(saved_path))
            if os.path.exists(saved_path):
                os.remove(saved_path)
        finally:
            if os.path.exists(temp_src):
                os.remove(temp_src)

    def test_raw_vault_file_csp_sandbox(self):
        """Verify serving html, svg, xml files from vault enforces attachment disposition and sandbox CSP."""
        vault_root = get_vault_dir()
        test_html = os.path.join(vault_root, "test_xss_probe.html")
        test_svg = os.path.join(vault_root, "test_probe.svg")
        with open(test_html, "w") as f:
            f.write("<h1>Test</h1><script>alert(1)</script>")
        with open(test_svg, "w") as f:
            f.write("<svg><script>alert(1)</script></svg>")

        try:
            # HTML file must have attachment disposition & sandbox CSP
            resp_html = self.client.get("/vault/test_xss_probe.html")
            self.assertEqual(resp_html.status_code, 200)
            self.assertIn("attachment", resp_html.headers.get("Content-Disposition", ""))
            self.assertIn("sandbox", resp_html.headers.get("Content-Security-Policy", ""))
            self.assertEqual(resp_html.headers.get("X-Content-Type-Options"), "nosniff")

            # SVG file must have attachment disposition & sandbox CSP
            resp_svg = self.client.get("/vault/test_probe.svg")
            self.assertEqual(resp_svg.status_code, 200)
            self.assertIn("attachment", resp_svg.headers.get("Content-Disposition", ""))
            self.assertIn("sandbox", resp_svg.headers.get("Content-Security-Policy", ""))
            self.assertEqual(resp_svg.headers.get("X-Content-Type-Options"), "nosniff")
        finally:
            if os.path.exists(test_html):
                os.remove(test_html)
            if os.path.exists(test_svg):
                os.remove(test_svg)

    def test_courses_url_scheme_validation(self):
        """Verify courses endpoints reject javascript: and other malicious URL schemes."""
        # 1. Direct code + url format with javascript:
        bad_payload = {"code": "CS201", "url": "javascript:fetch('/api/v1/config')"}
        resp = self.client.post("/api/v1/courses", json=bad_payload)
        self.assertEqual(resp.status_code, 400)
        self.assertIn("error", resp.get_json()["status"])

        # 2. Nested courses dict with javascript:
        bad_nested = {"courses": {"CS201": "javascript:alert(1)"}}
        resp2 = self.client.post("/api/courses", json=bad_nested)
        self.assertEqual(resp2.status_code, 400)

        # 3. Valid https:// URL is accepted
        good_payload = {"code": "CS201", "url": "https://moodle.iitr.ac.in/course/view.php?id=101"}
        resp3 = self.client.post("/api/v1/courses", json=good_payload)
        self.assertEqual(resp3.status_code, 200)
        self.assertEqual(resp3.get_json()["status"], "success")

    def test_dompurify_and_vault_preview_hardening(self):
        """Verify DOMPurify is vendored and utilized for markdown preview sanitization."""
        # Vendor file exists
        vendor_file = os.path.join(settings.BASE_DIR, "frontend", "static", "vendor", "dompurify.min.js")
        self.assertTrue(os.path.exists(vendor_file))

        # vault.html (rendered at /drive) loads dompurify
        resp = self.client.get("/drive")
        html = resp.data.decode("utf-8")
        self.assertIn('src="/static/vendor/dompurify.min.js"', html)

        # vault.js uses DOMPurify and escapes errors
        with open("frontend/static/js/vault.js", "r", encoding="utf-8") as f:
            vjs = f.read()
        self.assertIn("DOMPurify.sanitize(rawParsed)", vjs)
        self.assertIn("escapeHtml(e.message)", vjs)

    def test_omnistore_presence_and_initialization(self):
        """Verify OmniStore exists and is included in universal head_meta.html."""
        store_file = os.path.join(settings.BASE_DIR, "frontend", "static", "js", "utils", "store.js")
        self.assertTrue(os.path.exists(store_file))

        with open("frontend/templates/partials/head_meta.html", "r", encoding="utf-8") as f:
            meta = f.read()
        self.assertIn('src="/static/js/utils/store.js', meta)


if __name__ == "__main__":
    unittest.main()
