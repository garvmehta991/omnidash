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
