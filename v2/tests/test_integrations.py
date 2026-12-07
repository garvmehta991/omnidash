"""
Tests for OmniDash v2 Google Connections (`/api/v2/integrations/*`) and course persistence fixes.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from v2.backend.main import app
from v2.backend.services.db import db_get_config, init_db
from v2.backend.services.google_sync import _parse_ics_events, sync_drive_folders


@pytest.fixture(scope="module")
def client():
    init_db(force=True)
    with TestClient(app, headers={"Origin": "http://testserver"}) as test_client:
        yield test_client


def test_integrations_status_shape(client):
    res = client.get("/api/v2/integrations/status")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert "gmail" in data
    assert "calendar" in data
    assert "drive" in data
    assert data["calendar"]["omnidash_feed_path"] == "/calendar.ics"


def test_oauth_config_encrypted_and_not_leaked(client):
    raw_secret = "GOCSPX-super-secret-value-123"
    res = client.post(
        "/api/v2/integrations/google/oauth-config",
        json={"client_id": "123456.apps.googleusercontent.com", "client_secret": raw_secret},
    )
    assert res.status_code == 200

    stored = db_get_config("google_oauth_client")
    assert stored is not None
    assert stored["client_id"] == "123456.apps.googleusercontent.com"
    assert stored["client_secret"] != raw_secret
    assert str(stored["client_secret"]).startswith("enc:v1:")

    status_res = client.get("/api/v2/integrations/status").json()
    assert status_res["oauth_configured"] is True
    assert status_res["oauth_client_id"] == "123456.apps.googleusercontent.com"
    assert raw_secret not in str(status_res)

    auth_res = client.get("/api/v2/integrations/google/auth-url")
    assert auth_res.status_code == 200
    auth_url = auth_res.json()["auth_url"]
    assert "gmail.readonly" in auth_url
    assert "calendar.readonly" in auth_url
    assert "drive.readonly" in auth_url
    assert "state=" in auth_url


def test_drive_folder_rules_and_traversal_rejection(client):
    bad = client.post(
        "/api/v2/integrations/drive/folders",
        json={
            "folder_input": "1AbCDefGhIjKlMnOpQrStUv",
            "local_subfolder": "../escape",
            "name": "Evil",
        },
    )
    assert bad.status_code == 422

    bad_id = client.post(
        "/api/v2/integrations/drive/folders",
        json={"folder_input": "bad", "local_subfolder": "notes", "name": "BadID"},
    )
    assert bad_id.status_code == 422

    ok = client.post(
        "/api/v2/integrations/drive/folders",
        json={
            "folder_input": "https://drive.google.com/drive/folders/1AbCDefGhIjKlMnOpQrStUvWxYz?usp=sharing",
            "local_subfolder": "Academic/MSO103",
            "name": "MSO-103 Lectures",
        },
    )
    assert ok.status_code == 200
    folder = ok.json()["folder"]
    assert folder["drive_folder_id"] == "1AbCDefGhIjKlMnOpQrStUvWxYz"
    assert folder["local_subfolder"] == "Academic/MSO103"

    rule_id = folder["id"]
    listed = client.get("/api/v2/integrations/drive/folders").json()["folders"]
    assert any(item["id"] == rule_id for item in listed)

    deleted = client.delete(f"/api/v2/integrations/drive/folders/{rule_id}")
    assert deleted.status_code == 200

    missing = client.delete(f"/api/v2/integrations/drive/folders/{rule_id}")
    assert missing.status_code == 404


def test_calendar_ics_config_ssrf_validation(client):
    loopback_res = client.post(
        "/api/v2/integrations/calendar/config",
        json={"ics_url": "https://127.0.0.1/private.ics"},
    )
    assert loopback_res.status_code == 422

    plain_http = client.post(
        "/api/v2/integrations/calendar/config",
        json={"ics_url": "http://calendar.google.com/calendar/ical/test/basic.ics"},
    )
    assert plain_http.status_code == 422


def test_parse_ics_events_respects_minute_bounds():
    sample_ics = "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "BEGIN:VEVENT",
            "UID:evt-1@google.com",
            "SUMMARY:Late Night Sync",
            "DTSTART:20261206T235900",
            "DTEND:20261206T235900",
            "LOCATION:Room 101",
            "END:VEVENT",
            "END:VCALENDAR",
        ]
    )
    events = _parse_ics_events(sample_ics)
    assert len(events) == 1
    ev = events[0]
    assert ev["title"] == "Late Night Sync"
    assert ev["location"] == "Room 101"
    assert 0 <= ev["start_minutes"] < ev["end_minutes"] <= 1440


@pytest.mark.asyncio
async def test_drive_sync_downloads_allowed_and_skips_unsafe(monkeypatch, client):
    for existing in client.get("/api/v2/integrations/drive/folders").json().get("folders", []):
        if existing.get("drive_folder_id") == "1XyZAbCdEfGhIjKlMnOpQr":
            client.delete(f"/api/v2/integrations/drive/folders/{existing['id']}")

    rule_res = client.post(
        "/api/v2/integrations/drive/folders",
        json={
            "folder_input": "1XyZAbCdEfGhIjKlMnOpQr",
            "local_subfolder": "DriveSync",
            "name": "Sync Folder",
        },
    )
    assert rule_res.status_code == 200
    rule_id = rule_res.json()["folder"]["id"]

    async def fake_token():
        return "fake-access-token"

    monkeypatch.setattr("v2.backend.services.google_sync.get_valid_google_access_token", fake_token)

    class FakeResp:
        def __init__(self, status_code: int, json_data=None, content: bytes = b""):
            self.status_code = status_code
            self._json = json_data or {}
            self.content = content
            self.text = content.decode("utf-8", errors="ignore")

        def json(self):
            return self._json

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, headers=None, params=None):
            if url.endswith("/drive/v3/files"):
                return FakeResp(
                    200,
                    json_data={
                        "files": [
                            {
                                "id": "file_notes_1",
                                "name": "lecture1.md",
                                "mimeType": "text/markdown",
                                "size": "12",
                            },
                            {
                                "id": "file_doc_2",
                                "name": "Syllabus",
                                "mimeType": "application/vnd.google-apps.document",
                            },
                            {
                                "id": "file_bad_3",
                                "name": "malware.exe",
                                "mimeType": "application/octet-stream",
                                "size": "20",
                            },
                        ]
                    },
                )
            if "file_notes_1" in url:
                return FakeResp(200, content=b"# Lecture 1\n")
            if "file_doc_2/export" in url:
                return FakeResp(200, content=b"%PDF-1.4\n")
            return FakeResp(404)

    monkeypatch.setattr("v2.backend.services.google_sync.httpx.AsyncClient", FakeAsyncClient)

    from v2.backend.core.storage import vault_supervisor

    try:
        result = await sync_drive_folders(rule_id=rule_id)
        assert result["errors"] == []
        assert result["synced_files"] == 2
        assert (vault_supervisor.local_path / "DriveSync" / "lecture1.md").is_file()
        assert (vault_supervisor.local_path / "DriveSync" / "Syllabus.pdf").is_file()
        assert not (vault_supervisor.local_path / "DriveSync" / "malware.exe").exists()
    finally:
        client.delete(f"/api/v2/integrations/drive/folders/{rule_id}")


def test_timetable_events_date_range_filter(client):
    ev_in = client.post(
        "/api/v2/timetable/events",
        json={
            "title": "Range Inside Event",
            "category": "contest",
            "event_date": "2026-12-18",
            "start_minutes": 1200,
            "end_minutes": 1320,
            "is_recurring": False,
        },
    )
    assert ev_in.status_code == 201
    ev_in_id = ev_in.json()["event"]["id"]

    ev_out = client.post(
        "/api/v2/timetable/events",
        json={
            "title": "Range Outside Event",
            "category": "study",
            "event_date": "2027-01-15",
            "start_minutes": 600,
            "end_minutes": 660,
            "is_recurring": False,
        },
    )
    assert ev_out.status_code == 201
    ev_out_id = ev_out.json()["event"]["id"]

    try:
        r_ok = client.get("/api/v2/timetable/events?start_date=2026-12-01&end_date=2026-12-31")
        assert r_ok.status_code == 200
        ids = {e["id"] for e in r_ok.json()["events"]}
        assert ev_in_id in ids
        assert ev_out_id not in ids

        r_bad = client.get("/api/v2/timetable/events?start_date=2026-12-31&end_date=2026-12-01")
        assert r_bad.status_code == 422
    finally:
        client.delete(f"/api/v2/timetable/events/{ev_in_id}")
        client.delete(f"/api/v2/timetable/events/{ev_out_id}")


def test_midnight_spanning_contest_splits_across_days(client):
    from v2.backend.services.schedule_sync import upsert_timetable_event_from_due

    ev_id = "tt-test-midnight-split"
    try:
        first = upsert_timetable_event_from_due(
            event_id=ev_id,
            title="Codeforces Midnight Round",
            due_raw="2026-12-10T22:30:00+05:30",
            course_code="CODEFORCES",
            category="contest",
            duration_minutes=180,
        )
        assert first is not None
        assert first["event_date"] == "2026-12-10"
        assert first["start_minutes"] == 22 * 60 + 30
        assert first["end_minutes"] == 1440

        range_res = client.get("/api/v2/timetable/events?start_date=2026-12-10&end_date=2026-12-11")
        assert range_res.status_code == 200
        events_map = {e["id"]: e for e in range_res.json()["events"]}
        assert f"{ev_id}-d2" in events_map
        d2 = events_map[f"{ev_id}-d2"]
        assert d2["event_date"] == "2026-12-11"
        assert d2["start_minutes"] == 0
        assert d2["end_minutes"] == 90

        # Moving earlier on same day must remove the stale -d2 continuation block
        upsert_timetable_event_from_due(
            event_id=ev_id,
            title="Codeforces Evening Round",
            due_raw="2026-12-10T18:00:00+05:30",
            course_code="CODEFORCES",
            category="contest",
            duration_minutes=120,
        )
        after_res = client.get("/api/v2/timetable/events?start_date=2026-12-10&end_date=2026-12-11")
        after_ids = {e["id"] for e in after_res.json()["events"]}
        assert ev_id in after_ids
        assert f"{ev_id}-d2" not in after_ids
    finally:
        client.delete(f"/api/v2/timetable/events/{ev_id}")
        client.delete(f"/api/v2/timetable/events/{ev_id}-d2")


def test_inbox_imap_error_hides_false_connected_and_clears_queue(client):
    from v2.backend.services.db import db_save_inbox_item
    from v2.backend.services.inbox import _record_imap_sync_error, get_email_service_status, save_imap_config

    ok, _ = save_imap_config("student@example.com", "abcd efgh ijkl mnop")
    assert ok is True
    _record_imap_sync_error("IMAP connection failed: AUTHENTICATIONFAILED")

    status = get_email_service_status()
    assert status["imap_connected"] is False
    assert "AUTHENTICATIONFAILED" in (status.get("last_error") or "")

    assert db_save_inbox_item(
        {
            "id": "inb-test-stale-1",
            "msg_id": "msg-test-stale-1",
            "subject": "Old Pending Notice",
            "sender": "noreply@example.com",
            "snippet": "Reminder",
            "category": "announcement",
            "status": "pending",
        }
    )

    clr_imap = client.post("/api/v2/inbox/imap/clear")
    assert clr_imap.status_code == 200
    assert get_email_service_status()["last_error"] is None

    clr_q = client.post("/api/v2/inbox/clear-pending")
    assert clr_q.status_code == 200
    assert clr_q.json()["count"] == 0


def test_unified_google_sync_all_endpoint(client, monkeypatch):
    monkeypatch.setattr(
        "v2.backend.routers.integrations.sync_email_inbox",
        lambda days_back=7: (True, {"synced": 2, "new": 1}),
    )

    async def fake_cal():
        return {"synced_events": 3, "source": "oauth"}

    async def fake_drive(rule_id=None):
        return {"synced_files": 4, "errors": []}

    monkeypatch.setattr("v2.backend.routers.integrations.sync_google_calendar", fake_cal)
    monkeypatch.setattr("v2.backend.routers.integrations.sync_drive_folders", fake_drive)

    res = client.post("/api/v2/integrations/google/sync-all")
    assert res.status_code == 200
    results = res.json()["results"]
    assert results["gmail"]["ok"] is True
    assert results["gmail"]["new"] == 1
    assert results["calendar"]["synced_events"] == 3
    assert results["drive"]["synced_files"] == 4


@pytest.mark.asyncio
async def test_drive_sync_recursive_subfolders_and_skips_shortcuts(monkeypatch, client):
    for existing in client.get("/api/v2/integrations/drive/folders").json().get("folders", []):
        if existing.get("drive_folder_id") == "1Co78pDlkbp7Ins1l8Mk4dhZi2yKoDB1k":
            client.delete(f"/api/v2/integrations/drive/folders/{existing['id']}")

    rule_res = client.post(
        "/api/v2/integrations/drive/folders",
        json={
            "folder_input": "https://drive.google.com/drive/folders/1Co78pDlkbp7Ins1l8Mk4dhZi2yKoDB1k",
            "local_subfolder": "Class Work",
            "name": "Class Work",
        },
    )
    assert rule_res.status_code == 200
    rule_id = rule_res.json()["folder"]["id"]

    async def fake_token():
        return "fake-access-token"

    monkeypatch.setattr("v2.backend.services.google_sync.get_valid_google_access_token", fake_token)

    class FakeResp:
        def __init__(self, status_code: int, json_data=None, content: bytes = b""):
            self.status_code = status_code
            self._json = json_data or {}
            self.content = content
            self.text = content.decode("utf-8", errors="ignore")

        def json(self):
            return self._json

    class FakeRecursiveClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, headers=None, params=None):
            if url.endswith("/drive/v3/files"):
                q = (params or {}).get("q", "")
                if "'1Co78pDlkbp7Ins1l8Mk4dhZi2yKoDB1k'" in q:
                    return FakeResp(
                        200,
                        json_data={
                            "files": [
                                {
                                    "id": "sub_21",
                                    "name": "2.1",
                                    "mimeType": "application/vnd.google-apps.folder",
                                },
                                {
                                    "id": "shortcut_1",
                                    "name": "Saviour CSE",
                                    "mimeType": "application/vnd.google-apps.shortcut",
                                },
                                {
                                    "id": "root_pdf",
                                    "name": "Course Structure.pdf",
                                    "mimeType": "application/pdf",
                                    "size": "9",
                                },
                            ]
                        },
                    )
                if "'sub_21'" in q:
                    return FakeResp(
                        200,
                        json_data={
                            "files": [
                                {
                                    "id": "sub_notes_1",
                                    "name": "algo_notes.md",
                                    "mimeType": "text/markdown",
                                    "size": "14",
                                },
                            ]
                        },
                    )
            if "root_pdf" in url:
                return FakeResp(200, content=b"%PDF-1.4\n")
            if "sub_notes_1" in url:
                return FakeResp(200, content=b"# Algorithms\n")
            return FakeResp(404)

    monkeypatch.setattr("v2.backend.services.google_sync.httpx.AsyncClient", FakeRecursiveClient)

    from v2.backend.core.storage import vault_supervisor

    try:
        result = await sync_drive_folders(rule_id=rule_id)
        assert result["errors"] == []
        assert result["synced_files"] == 2
        assert (vault_supervisor.local_path / "Class Work" / "Course Structure.pdf").is_file()
        assert (vault_supervisor.local_path / "Class Work" / "2.1" / "algo_notes.md").is_file()
        assert not (vault_supervisor.local_path / "Class Work" / "Saviour CSE").exists()
    finally:
        client.delete(f"/api/v2/integrations/drive/folders/{rule_id}")


def test_custom_milestones_and_configurable_habits(client):
    # 1. Milestones CRUD + primary sync to /api/v2/config
    ms_res = client.put(
        "/api/v2/milestones",
        json={
            "milestones": [
                {
                    "id": "ms-sem",
                    "title": "Spring Endterms",
                    "target_date": "2027-05-10T09:00:00+05:30",
                    "category": "academic",
                    "is_primary": False,
                },
                {
                    "id": "ms-icpc",
                    "title": "ICPC Regionals",
                    "target_date": "2027-01-15T10:00:00+05:30",
                    "category": "contest",
                    "is_primary": True,
                },
            ]
        },
    )
    assert ms_res.status_code == 200
    ms_list = ms_res.json()["milestones"]
    assert len(ms_list) == 2
    assert next(m for m in ms_list if m["id"] == "ms-icpc")["is_primary"] is True

    cfg_res = client.get("/api/v2/config").json()["config"]
    assert cfg_res["intern_target_title"] == "ICPC Regionals"
    assert cfg_res["intern_target_date"] == "2027-01-15T10:00:00+05:30"

    # 2. Switch Habit Modes & customize items
    mode_res = client.put("/api/v2/habits/mode", json={"mode_id": "builder"})
    assert mode_res.status_code == 200
    assert mode_res.json()["data"]["active_mode"] == "builder"

    cust_res = client.put(
        "/api/v2/habits/items",
        json={
            "mode_id": "builder",
            "items": [
                {"id": "sys_design", "label": "Systems Design Note", "hint": "15 min writeup"},
                {"id": "ship", "label": "Deep Build Block", "hint": "60 min focus"},
            ],
        },
    )
    assert cust_res.status_code == 200
    assert cust_res.json()["data"]["total"] == 2

    tog_res = client.post("/api/v2/ritual/toggle", json={"item": "sys_design"})
    assert tog_res.status_code == 200
    assert tog_res.json()["data"]["count"] == 1
    assert tog_res.json()["data"]["commitments"]["sys_design"] is True

    # Reset back to semester or contest mode cleanly
    client.put("/api/v2/habits/mode", json={"mode_id": "contest"})


def test_db_backed_course_aliases_and_email_triage_rules(client):
    from v2.backend.services.capture import parse_and_capture
    from v2.backend.services.config import load_courses
    from v2.backend.services.inbox import parse_email_for_events

    try:
        # Ensure target course exists in isolated DB before testing alias resolution
        existing_courses = load_courses()
        target_code = next(iter(existing_courses.keys()), "CSC-203")
        if target_code not in existing_courses:
            c_res = client.post(
                "/api/v2/courses",
                json={"code": target_code, "name": "Algorithms", "url": ""},
            )
            assert c_res.status_code == 200

        # 1. Custom course alias persisted in DB drives quick-capture course extraction
        a_res = client.put(
            "/api/v2/rules/course-aliases",
            json={"aliases": {"qcomp": target_code, "algorithms": target_code}},
        )
        assert a_res.status_code == 200
        cap = parse_and_capture("dl: qcomp problem set due tomorrow 18:00")
        assert cap["type"] == "deadline"
        assert cap["item"]["course"] == target_code
        client.delete(f"/api/v2/deadlines/{cap['item']['id']}")

        # 2. Custom email triage rules drive dynamic noise & trigger classification
        t_res = client.put(
            "/api/v2/rules/email-triage",
            json={
                "event_keywords": ["hackathon", "specialtrigger"],
                "noise_triggers": ["ignore this circular"],
                "noise_sender_domains": ["spam.example.com"],
            },
        )
        assert t_res.status_code == 200

        courses = load_courses()
        matched = parse_email_for_events(
            subject="SpecialTrigger Briefing",
            sender="coord@iitr.ac.in",
            body_text="Mandatory specialtrigger meeting on 20 Dec 2026 at 17:00",
            courses=courses,
            msg_id="msg-custom-rule-1",
        )
        assert len(matched) == 1

        suppressed = parse_email_for_events(
            subject="SpecialTrigger Update",
            sender="digest@spam.example.com",
            body_text="SpecialTrigger tomorrow 10:00",
            courses=courses,
            msg_id="msg-custom-rule-2",
        )
        assert suppressed == []
    finally:
        reset_res = client.post("/api/v2/rules/reset", json={"target": "all"})
        assert reset_res.status_code == 200
