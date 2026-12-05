"""
Unit and integration tests for OmniDash Email & Inbox Event Connector (Phase 6).
Tests forwarded email parsing, event extraction, IMAP config management,
candidate saving/dismissal, and API endpoints.
"""

from unittest.mock import patch, MagicMock
import pytest
from backend.factory import create_app
from backend.services.inbox import (
    clean_forwarded_email,
    normalize_forwarded_message,
    parse_ics_calendar,
    parse_email_for_events,
    parse_email_for_event,
    get_imap_config,
    save_imap_config,
    disconnect_email,
    get_email_service_status,
    save_inbox_candidate_to_deadlines,
    dismiss_inbox_candidate,
)
from backend.services.db import db_save_inbox_item, db_list_inbox_items, db_get_inbox_item


@pytest.fixture
def test_client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


class TestForwardedEmailParsing:
    def test_clean_forwarded_email_standard_forward(self):
        subject = "Fwd: Fw: CST-107 Quiz Announcement"
        sender = "college-admin@university.edu"
        body = (
            "Hey everyone, forwarding this message from the professor:\n"
            "---------- Forwarded message ---------\n"
            "From: Prof. Sharma <sharma@cs.university.edu>\n"
            "Date: Mon, Oct 19, 2026 at 10:00 AM\n"
            "Subject: CST-107 Quiz Announcement\n\n"
            "The quiz on Dynamic Programming will be held on Oct 25 at 5:00 PM."
        )
        clean_sub, actual_sender, inner_body = clean_forwarded_email(subject, sender, body)
        assert clean_sub == "CST-107 Quiz Announcement"
        assert "Prof. Sharma" in actual_sender or "sharma@cs.university.edu" in actual_sender
        assert "Dynamic Programming" in inner_body

    def test_clean_forwarded_email_direct_email(self):
        subject = "Internship OA Shortlist Announcement"
        sender = "recruiter@techcorp.com"
        body = "Congratulations, you have been shortlisted for the online assessment."
        clean_sub, actual_sender, inner_body = clean_forwarded_email(subject, sender, body)
        assert clean_sub == "Internship OA Shortlist Announcement"
        assert actual_sender == "recruiter@techcorp.com"
        assert inner_body == body


class TestEventCandidateExtraction:
    def test_parse_email_for_event_with_course_and_date(self):
        courses = {"CST-107": {"name": "Algorithms"}}
        subject = "Fwd: CST-107 Project Submission Deadline"
        sender = "forwarder@gmail.com"
        body = (
            "---------- Forwarded message ---------\n"
            "From: Teaching Assistant <ta@university.edu>\n"
            "Subject: CST-107 Project Submission\n\n"
            "Your final project submission is due on 28 Oct at 11:59 pm."
        )
        res = parse_email_for_event(subject, sender, body, courses, "msg-001")
        assert res is not None
        assert res["course"] == "CST-107"
        assert "Project" in res["subject"]
        assert "2026-10-28" in res["guessed_date"]
        assert res["status"] == "pending"

    def test_parse_email_for_event_ignores_non_events(self):
        courses = {"CST-107": {"name": "Algorithms"}}
        subject = "Lunch menu for next week"
        sender = "cafeteria@university.edu"
        body = "Here is the menu for Monday through Friday."
        res = parse_email_for_event(subject, sender, body, courses, "msg-002")
        assert res is None


class TestInboxConfigurationAndLifecycle:
    def test_save_imap_config_validation(self):
        ok, msg = save_imap_config("", "")
        assert not ok
        assert "required" in msg.lower()

    @patch("imaplib.IMAP4_SSL")
    def test_save_imap_config_success(self, mock_imap_cls):
        mock_instance = MagicMock()
        mock_imap_cls.return_value = mock_instance
        mock_instance.login.return_value = ("OK", [b"Logged in"])

        ok, msg = save_imap_config("garvmehta441@gmail.com", "abcd efgh ijkl mnop")
        assert ok
        assert "garvmehta441@gmail.com" in msg

        cfg = get_imap_config()
        assert cfg is not None
        assert cfg["email"] == "garvmehta441@gmail.com"
        assert cfg["app_password"] == "abcdefghijklmnop"

        status = get_email_service_status()
        assert status["connected"] is True
        assert status["mode"] == "imap"
        assert status["email_address"] == "garvmehta441@gmail.com"

        # Now disconnect
        disconnect_email()
        cfg_after = get_imap_config()
        assert cfg_after is None

        status_after = get_email_service_status()
        assert status_after["connected"] is False

    def test_candidate_save_and_dismiss_lifecycle(self):
        item = {
            "id": "cand-test-99",
            "msg_id": "mid-99",
            "subject": "TOC Assignment 3",
            "sender": "prof@university.edu",
            "snippet": "Submit on Moodle",
            "guessed_date": "2026-11-01T23:59:00+05:30",
            "course": "TOC",
            "status": "pending",
        }
        db_save_inbox_item(item)

        items = db_list_inbox_items("pending")
        matching = [i for i in items if i["id"] == "cand-test-99"]
        assert len(matching) == 1

        # Test save to deadlines
        ok, msg = save_inbox_candidate_to_deadlines("cand-test-99")
        assert ok
        assert "Saved to schedule" in msg

        item_db = db_get_inbox_item("cand-test-99")
        assert item_db["status"] == "saved"

        # Test dismiss
        item2 = dict(item, id="cand-test-100", msg_id="mid-100")
        db_save_inbox_item(item2)
        ok_d, msg_d = dismiss_inbox_candidate("cand-test-100")
        assert ok_d
        item2_db = db_get_inbox_item("cand-test-100")
        assert item2_db["status"] == "dismissed"


class TestInboxAPIRoutes:
    def test_api_inbox_get(self, test_client):
        res = test_client.get("/api/inbox")
        assert res.status_code == 200
        data = res.get_json()
        assert data["status"] == "ok"
        assert "items" in data
        assert "connected" in data

    def test_api_inbox_config_validation(self, test_client):
        res = test_client.post("/api/inbox/config", json={"email": "garvmehta441@gmail.com", "app_password": ""})
        assert res.status_code == 400
        data = res.get_json()
        assert data["status"] == "error"

    @patch("imaplib.IMAP4_SSL")
    def test_api_inbox_config_and_disconnect(self, mock_imap_cls, test_client):
        mock_instance = MagicMock()
        mock_imap_cls.return_value = mock_instance
        mock_instance.login.return_value = ("OK", [b"Logged in"])
        mock_instance.search.return_value = ("OK", [b""])

        res = test_client.post("/api/inbox/config", json={
            "email": "garvmehta441@gmail.com",
            "app_password": "abcd efgh ijkl mnop"
        })
        assert res.status_code == 200
        data = res.get_json()
        assert data["status"] == "ok"

        # Disconnect API
        disc_res = test_client.post("/api/inbox/disconnect")
        assert disc_res.status_code == 200
        disc_data = disc_res.get_json()
        assert disc_data["status"] == "ok"

    def test_api_inbox_get_single_item(self, test_client):
        item = {
            "id": "cand-single-preview",
            "msg_id": "mid-single-preview",
            "subject": "Fwd: [CS301] Endsem Project Submission Details",
            "sender": "instructor@iitr.ac.in",
            "snippet": "Submit report by Friday 5 PM on moodle.",
            "guessed_date": "2026-11-20T17:00:00+05:30",
            "course": "CS301",
            "status": "pending",
        }
        db_save_inbox_item(item)

        res = test_client.get("/api/inbox/cand-single-preview")
        assert res.status_code == 200
        data = res.get_json()
        assert data["status"] == "ok"
        assert data["item"]["id"] == "cand-single-preview"
        assert data["item"]["subject"] == "Fwd: [CS301] Endsem Project Submission Details"
        assert data["item"]["sender"] == "instructor@iitr.ac.in"

    def test_api_inbox_save_with_custom_short_title(self, test_client):
        from backend.services.config import load_deadlines
        item = {
            "id": "cand-edit-schedule",
            "msg_id": "mid-edit-schedule",
            "subject": "Fwd: Important Notice Regarding Batch 2026 Midterm Lab Evaluation Schedule",
            "sender": "coord@iitr.ac.in",
            "snippet": "Lab evaluation at 2 PM.",
            "guessed_date": "2026-11-15T14:00:00+05:30",
            "course": "CS201",
            "status": "pending",
        }
        db_save_inbox_item(item)

        # Save with short custom title & verified due date
        res = test_client.post("/api/inbox/cand-edit-schedule/save", json={
            "title": "Midterm Lab Exam",
            "course": "CS201",
            "due_date": "2026-11-15T14:00:00+05:30",
        })
        assert res.status_code == 200
        data = res.get_json()
        assert data["status"] == "ok"

        # Verify candidate marked saved
        saved_item = db_get_inbox_item("cand-edit-schedule")
        assert saved_item["status"] == "saved"

        # Verify deadline created with the short customized title
        deadlines = load_deadlines(max_completed_age_days=None)
        matching_dl = [d for d in deadlines if d.get("title") == "Midterm Lab Exam"]
        assert len(matching_dl) >= 1
        assert matching_dl[0]["course"] == "CS201"
        assert matching_dl[0]["due_date"] == "2026-11-15T14:00:00+05:30"


class TestMultiClientForwardedEmails:
    def test_outlook_exchange_forward_header(self):
        subject = "FW: Midsem Examination Guidelines"
        sender = "student@college.edu"
        body = (
            "FYI\n\n"
            "-----Original Message-----\n"
            "From: Academic Section <academics@college.edu>\n"
            "Sent: Tuesday, October 20, 2026 10:15 AM\n"
            "To: all-students@college.edu\n"
            "Subject: Midsem Examination Guidelines\n\n"
            "Midsem examination starts on 26 Oct 2026 at 9:00 AM."
        )
        sub, snd, bdy, dt = normalize_forwarded_message(subject, sender, body)
        assert sub == "Midsem Examination Guidelines"
        assert "academics@college.edu" in snd
        assert dt is not None
        assert dt.day == 20
        assert dt.month == 10
        assert "Midsem examination starts" in bdy

    def test_apple_mail_forward_header(self):
        subject = "Fwd: Lab Viva Schedule"
        sender = "me@icloud.com"
        body = (
            "Check this out:\n\n"
            "Begin forwarded message:\n\n"
            "From: Dr. Gupta <gupta@cs.univ.edu>\n"
            "Subject: CST-107 Lab Viva Schedule\n"
            "Date: 21 October 2026 at 3:30:00 PM IST\n\n"
            "Viva will be conducted on 28 Oct 2026 starting 10:00 AM."
        )
        sub, snd, bdy, dt = normalize_forwarded_message(subject, sender, body)
        assert sub == "CST-107 Lab Viva Schedule"
        assert "gupta@cs.univ.edu" in snd
        assert "Viva will be conducted" in bdy


class TestCalendarInviteParsing:
    def test_ics_calendar_invite_utc_to_ist(self):
        courses = {"CSC-203": {"name": "Design and Analysis of Algorithms"}}
        ics_data = (
            "BEGIN:VCALENDAR\n"
            "VERSION:2.0\n"
            "BEGIN:VEVENT\n"
            "SUMMARY:Barclays Online Assessment Round 1\n"
            "DTSTART:20261025T140000Z\n"
            "DTEND:20261025T160000Z\n"
            "DESCRIPTION:Join using the test link https://assessment.hackerrank.com/tests/123\n"
            "LOCATION:Online / HackerRank\n"
            "END:VEVENT\n"
            "END:VCALENDAR\n"
        )
        events = parse_ics_calendar(ics_data)
        assert len(events) == 1
        ev = events[0]
        assert ev["summary"] == "Barclays Online Assessment Round 1"
        # 14:00 UTC == 19:30 IST (+05:30)
        assert "2026-10-25T19:30:00+05:30" in ev["start_dt"]

        # Test integration with parse_email_for_events
        cands = parse_email_for_events(
            subject="Invitation: Barclays OA",
            sender="recruiter@barclays.com",
            body_text="Please check attached invite.",
            courses=courses,
            msg_id="barclays-oa-1",
            ics_content=ics_data
        )
        assert len(cands) == 1
        assert cands[0]["category"] == "career"
        assert cands[0]["confidence"] == "high"
        assert "2026-10-25T19:30:00+05:30" in cands[0]["guessed_date"]


class TestDiverseDateAndWindowExtraction:
    def test_dmy_slashes_and_dashes(self):
        courses = {"CST-107": {"name": "Cryptography"}}
        subject = "Notice: CST-107 Assignment 3 Deadline"
        body = "Please note that CST-107 Assignment 3 is due on 28/10/2026 by 23:59."
        cand = parse_email_for_event(subject, "prof@univ.edu", body, courses, "msg-dmy-1")
        assert cand is not None
        assert "2026-10-28" in cand["guessed_date"]
        assert cand["course"] == "CST-107"

    def test_relative_date_anchored_to_email_sent_date(self):
        courses = {"CST-107": {"name": "Cryptography"}}
        subject = "Fwd: CST-107 Quiz"
        body = (
            "---------- Forwarded message ---------\n"
            "From: Prof. Sharma <sharma@univ.edu>\n"
            "Date: 15 Oct 2026 10:00:00 +0530\n"
            "Subject: CST-107 Quiz Announcement\n\n"
            "The quiz is scheduled for tomorrow at 5pm."
        )
        # Email sent on 15 Oct -> 'tomorrow' is 16 Oct, NOT today's date!
        cand = parse_email_for_event(subject, "forwarder@gmail.com", body, courses, "msg-rel-1")
        assert cand is not None
        assert "2026-10-16" in cand["guessed_date"]


class TestCourseAndSubjectAliasing:
    def test_subject_alias_algorithms_and_crypto(self):
        courses = {
            "CSC-203": {"name": "Design and Analysis of Algorithms"},
            "CST-107": {"name": "Cryptography"},
            "CSC-201": {"name": "Computer Organization & Architecture"},
        }
        # Mention informal subject name 'Algorithms' without catalog code 'CSC-203'
        body1 = "The midterm examination for Algorithms will take place on 28 Oct 2026 at 10:00 AM."
        cand1 = parse_email_for_event("Midterm Announcement", "dean@univ.edu", body1, courses, "msg-alias-1")
        assert cand1 is not None
        assert cand1["course"] == "CSC-203"

        # Mention informal subject name 'Cryptography' without 'CST-107'
        body2 = "Cryptography project submission deadline is 30 Oct 2026 at 23:59."
        cand2 = parse_email_for_event("Project Deadline", "prof@univ.edu", body2, courses, "msg-alias-2")
        assert cand2 is not None
        assert cand2["course"] == "CST-107"


class TestSpamAndReceiptRejection:
    def test_moodle_submission_receipt_rejected(self):
        courses = {"CST-107": {"name": "Cryptography"}}
        body = (
            "Dear Student, your submission has been received for CST-107 Assignment 1.\n"
            "Submission status: submitted for grading on 20 Oct 2026."
        )
        cand = parse_email_for_event("Submission received: CST-107 Assignment 1", "moodle@univ.edu", body, courses, "msg-spam-1")
        assert cand is None

    def test_marketing_newsletter_rejected(self):
        courses = {"CSC-203": {"name": "Design and Analysis of Algorithms"}}
        body = "Here is your weekly digest of top stories from GeeksforGeeks and LeetCode."
        cand = parse_email_for_event("Weekly digest: Algorithms newsletter", "news@gfg.org", body, courses, "msg-spam-2")
        assert cand is None


class TestMultiEventCircularSplitting:
    def test_bulleted_midsem_schedule_splits_into_multiple_items(self):
        courses = {
            "CST-107": {"name": "Cryptography"},
            "CSC-201": {"name": "Computer Organization & Architecture"},
            "CSC-203": {"name": "Design and Analysis of Algorithms"},
        }
        subject = "Mid-Term Examination Schedule Autumn 2026"
        body = (
            "Dear Students, please find the midterm exam timetable below:\n\n"
            "- CST-107 Cryptography: 26 Oct 2026 at 10:00 AM\n"
            "- CSC-201 Computer Organization: 28 Oct 2026 at 10:00 AM\n"
            "- CSC-203 Algorithms: 31 Oct 2026 at 2:00 PM\n\n"
            "Best of luck."
        )
        cands = parse_email_for_events(subject, "dean@univ.edu", body, courses, "circular-autumn-2026")
        assert len(cands) == 3

        courses_found = [c["course"] for c in cands]
        assert "CST-107" in courses_found
        assert "CSC-201" in courses_found
        assert "CSC-203" in courses_found

        # Verify distinct compound msg_ids
        msg_ids = [c["msg_id"] for c in cands]
        assert len(set(msg_ids)) == 3
        assert "circular-autumn-2026#event-1" in msg_ids

        # Verify correct category and high confidence
        for c in cands:
            assert c["category"] == "exam"
            assert c["confidence"] == "high"


class TestEmailHTMLSanitizerAndLinkification:
    def test_sanitize_email_html_removes_dangerous_tags_and_scripts(self):
        from backend.services.inbox import sanitize_email_html
        dirty_html = (
            '<div>'
            '<p>Please review Assignment 8.</p>'
            '<script>alert("xss")</script>'
            '<iframe src="https://attacker.com/malicious"></iframe>'
            '<img src="x" onerror="alert(1)">'
            '<a href="javascript:alert(2)">Click here</a>'
            '</div>'
        )
        clean_html = sanitize_email_html(dirty_html)
        assert "<script>" not in clean_html
        assert "alert(" not in clean_html
        assert "<iframe>" not in clean_html
        assert "onerror" not in clean_html
        assert "javascript:" not in clean_html
        assert "Please review Assignment 8." in clean_html

    def test_sanitize_email_html_preserves_safe_formatting_and_adds_noopener(self):
        from backend.services.inbox import sanitize_email_html
        safe_html = (
            '<div style="font-family: Arial;">'
            '<b>Dear Students,</b><br>'
            '<p>Here is your assignment link:</p>'
            '<a href="https://scholar.google.co.in/citations?user=test">Google Scholar</a>'
            '</div>'
        )
        clean = sanitize_email_html(safe_html)
        assert "<b>Dear Students,</b>" in clean
        assert 'href="https://scholar.google.co.in/citations?user=test"' in clean
        assert 'target="_blank"' in clean
        assert 'rel="noopener noreferrer"' in clean
        assert 'class="email-link"' in clean

    def test_linkify_plain_text(self):
        from backend.services.inbox import linkify_plain_text
        plain_text = (
            "Ram Jiwari\n"
            "Google scholar @@ https://scholar.google.co.in/citations?user=lSX3PyIAAAAJ&hl=en\n"
            "Webpage @@ https://www.iitr.ac.in/~MA/Ramjiwri\n"
            "Email: test@example.com."
        )
        linkified = linkify_plain_text(plain_text)
        assert '<a href="https://scholar.google.co.in/citations?user=lSX3PyIAAAAJ&amp;hl=en"' in linkified
        assert '<a href="https://www.iitr.ac.in/~MA/Ramjiwri"' in linkified
        assert 'class="email-link"' in linkified
        assert 'target="_blank"' in linkified


class TestAttachmentAPIAndSaveToVault:
    def test_attachment_download_and_save_to_vault_lifecycle(self, test_client, tmp_path):
        import uuid
        unique_id = uuid.uuid4().hex[:8]
        test_item_id = f"item-{unique_id}"
        test_msg_id = f"msg-{unique_id}"

        # 1. Setup mock vault directory
        vault_root = tmp_path / "mock_vault"
        vault_root.mkdir()
        course_dir = vault_root / "Class Work" / "2.1" / "MAB-103 Numerical Methods"
        course_dir.mkdir(parents=True)

        # 2. Create mock attachment file in runtime
        att_dir = tmp_path / "runtime_att" / test_item_id
        att_dir.mkdir(parents=True)
        pdf_file = att_dir / "Assignment_8_MAB103.pdf"
        pdf_file.write_bytes(b"%PDF-1.4 mock pdf content for numerical methods assignment")

        # 3. Create inbox item in database
        item = {
            "id": test_item_id,
            "msg_id": test_msg_id,
            "subject": "Assignment-8",
            "sender": "prof@ma.iitr.ac.in",
            "course": "MAB-103",
            "category": "assignment",
            "status": "pending",
            "guessed_date": "2026-11-02T01:18:00+05:30",
            "confidence": "high",
            "attachments": [
                {
                    "idx": 0,
                    "filename": "Assignment_8_MAB103.pdf",
                    "original_name": "Assignment_8_MAB103.pdf",
                    "size": len(pdf_file.read_bytes()),
                    "size_str": "56 B",
                    "content_type": "application/pdf",
                    "file_path": str(pdf_file),
                    "is_pdf": True,
                    "is_image": False,
                }
            ],
            "html_body": "<div>Dear Students, see attached assignment.</div>",
        }
        db_save_inbox_item(item)

        # 4. Test GET attachment endpoint
        res = test_client.get(f"/api/inbox/{test_item_id}/attachment/0")
        assert res.status_code == 200
        assert res.mimetype == "application/pdf"
        assert "attachment" in res.headers.get("Content-Disposition", "")
        assert b"%PDF-1.4 mock pdf content" in res.data

        # 5. Test invalid index returns 404
        res_invalid = test_client.get(f"/api/inbox/{test_item_id}/attachment/99")
        assert res_invalid.status_code == 404

        # 6. Test save attachment to vault
        with patch("backend.services.inbox.get_vault_dir", return_value=str(vault_root)), \
             patch("backend.services.inbox.is_vault_mounted", return_value=True):
            save_res = test_client.post(
                f"/api/inbox/{test_item_id}/attachment/0/save-to-vault",
                headers={"Origin": "http://127.0.0.1:5000"}
            )
            assert save_res.status_code == 200
            data = save_res.get_json()
            assert data["status"] == "ok"
            assert data["filename"] == "Assignment_8_MAB103.pdf"
            assert "Class Work/2.1/MAB-103 Numerical Methods" in data["vault_path"]

            # Verify saved file exists on disk
            saved_file = course_dir / "Assignment_8_MAB103.pdf"
            assert saved_file.exists()
            assert saved_file.read_bytes() == b"%PDF-1.4 mock pdf content for numerical methods assignment"

            # 7. Test save duplicate appends counter
            dup_res = test_client.post(
                f"/api/inbox/{test_item_id}/attachment/0/save-to-vault",
                headers={"Origin": "http://127.0.0.1:5000"}
            )
            assert dup_res.status_code == 200
            dup_data = dup_res.get_json()
            assert dup_data["filename"] == "Assignment_8_MAB103 (1).pdf"
            assert (course_dir / "Assignment_8_MAB103 (1).pdf").exists()


class TestSecurityHardeningAudits:
    def test_vault_path_containment_rejects_system_roots(self):
        from backend.services.vault import configure_vault_drive
        ok1, msg1 = configure_vault_drive("/")
        assert not ok1
        assert "external drive" in msg1.lower() or "restricted" in msg1.lower()

        ok2, msg2 = configure_vault_drive("/etc")
        assert not ok2

    def test_vault_rename_extension_enforcement(self, tmp_path):
        from backend.services.vault import rename_vault_item
        vault_root = tmp_path / "vroot"
        vault_root.mkdir()
        test_file = vault_root / "document.pdf"
        test_file.write_text("dummy")

        with patch("backend.services.vault.get_vault_dir", return_value=str(vault_root)), \
             patch("backend.services.vault.is_vault_mounted", return_value=True):
            # Attempt to rename to executable .sh or .py
            ok_sh, msg_sh = rename_vault_item("document.pdf", "document.sh")
            assert not ok_sh
            assert "extension" in msg_sh.lower() or "not allowed" in msg_sh.lower()

            # Attempt to rename to hidden dotfile
            ok_dot, msg_dot = rename_vault_item("document.pdf", ".hidden_file")
            assert not ok_dot

    def test_vault_soft_delete_and_classwork_protection(self, tmp_path):
        from backend.services.vault import delete_vault_item
        vault_root = tmp_path / "vroot"
        vault_root.mkdir()
        class_work = vault_root / "Class Work"
        class_work.mkdir()
        normal_file = vault_root / "temp_notes.txt"
        normal_file.write_text("notes")

        with patch("backend.services.vault.get_vault_dir", return_value=str(vault_root)), \
             patch("backend.services.vault.is_vault_mounted", return_value=True):
            # Deleting Class Work directory must be blocked
            ok_cw, msg_cw = delete_vault_item("Class Work")
            assert not ok_cw
            assert "protection" in msg_cw.lower() or "blocked" in msg_cw.lower()

            # Deleting normal file should move it to .trash
            ok_norm, msg_norm = delete_vault_item("temp_notes.txt")
            assert ok_norm
            assert not normal_file.exists()
            trash_dir = vault_root / ".trash"
            assert trash_dir.exists()
            assert any("temp_notes.txt" in f.name for f in trash_dir.iterdir())

    def test_config_api_masks_admin_password(self, test_client):
        res = test_client.get("/api/config")
        assert res.status_code == 200
        data = res.get_json()
        assert "admin_password" not in data.get("config", {})
