"""
Integration tests for OmniDash v2 FastAPI endpoints.
Verifies all REST APIs, data contracts, and WebSocket gateway.
"""

import json
import pytest
from fastapi.testclient import TestClient

from v2.backend.main import app
from v2.backend.core.config import settings
from v2.backend.core.storage import vault_supervisor
from v2.backend.services.db import init_db as init_v1_sync_db


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("v2_api")
    v2_data_dir = tmp_dir / "v2_data"
    runtime_dir = v2_data_dir / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    db_file = runtime_dir / "test_omnidash.db"
    local_vault = tmp_dir / "local_vault"
    ext_vault = tmp_dir / "ext_vault"
    local_vault.mkdir()
    ext_vault.mkdir()
    (ext_vault / ".omnidash_vault").write_text("test-sentinel\n", encoding="utf-8")

    mp = pytest.MonkeyPatch()
    mp.setenv("OMNIDASH_V2_DATA_DIR", str(v2_data_dir))
    mp.setenv("OMNIDASH_DB_PATH", str(db_file))
    mp.setenv("OMNIDASH_VAULT_DIR", str(ext_vault))
    mp.setenv("OMNIDASH_EXTERNAL_VAULT_DIR", str(ext_vault))
    mp.setenv("OMNIDASH_USER_VAULT_DIR", str(local_vault))
    mp.setattr(vault_supervisor, "local_path", local_vault)
    mp.setattr(vault_supervisor, "ext_path", ext_vault)

    init_v1_sync_db(force=True)

    with TestClient(app, headers={"Origin": "http://testserver"}) as test_client:
        yield test_client

    mp.undo()
    vault_supervisor.reset_paths()
    settings.clear_overrides()


def test_healthz(client):
    res = client.get("/healthz")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["engine"] == "FastAPI ASGI"

    res_api = client.get("/api/v2/health")
    assert res_api.status_code == 200
    assert res_api.json()["status"] == "ok"


def test_dashboard_summary(client):
    res = client.get("/api/v2/dashboard/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    for key in (
        "config",
        "deadlines",
        "courses",
        "contests",
        "ritual",
        "quote",
        "codeforces",
        "inbox",
        "quick_notes",
        "gamification",
    ):
        assert key in data


def test_spa_serving_and_route_fallback(client):
    # Root path
    res_root = client.get("/")
    assert res_root.status_code == 200
    assert '<div id="root">' in res_root.text

    # Route fallback for client-side routing
    res_arena = client.get("/arena")
    assert res_arena.status_code == 200
    assert '<div id="root">' in res_arena.text


def test_vitals_endpoint(client):
    res = client.get("/api/v2/vitals")
    assert res.status_code == 200
    data = res.json()
    assert "cpu" in data
    assert "memory" in data
    assert "uptime" in data
    assert "storage" in data
    assert data["storage"]["tier"] in ("online_rw", "read_only", "disconnected")


def test_contests_endpoint(client):
    res = client.get("/api/v2/contests")
    assert res.status_code == 200
    data = res.json()
    assert "contests" in data
    assert "platform_counts" in data


def test_academic_endpoints(client):
    # Courses
    res_c = client.get("/api/v2/courses")
    assert res_c.status_code == 200
    assert "courses" in res_c.json()

    # Timetable
    res_t = client.get("/api/v2/timetable")
    assert res_t.status_code == 200
    t_data = res_t.json()
    assert len(t_data["days"]) == 5
    assert len(t_data["time_slots"]) == 10
    assert len(t_data["grid"]) == 10

    # Calendar Feed
    res_ics = client.get("/calendar.ics")
    assert res_ics.status_code == 200
    assert "BEGIN:VCALENDAR" in res_ics.text
    assert "END:VCALENDAR" in res_ics.text


def test_deadlines_crud(client):
    # Create deadline
    new_dl = {
        "course": "CSC-203",
        "title": "V2 Greenfield Test Assignment",
        "due": "Tomorrow, 11:59 PM",
        "type": "assignment",
    }
    res_post = client.post("/api/v2/deadlines", json=new_dl)
    assert res_post.status_code == 200
    created = res_post.json()["deadline"]
    dl_id = created["id"]
    assert created["title"] == "V2 Greenfield Test Assignment"

    # Edit deadline
    res_patch = client.patch(
        f"/api/v2/deadlines/{dl_id}",
        json={"title": "V2 Updated Assignment", "course": "CSC-201"},
    )
    assert res_patch.status_code == 200
    assert res_patch.json()["deadline"]["title"] == "V2 Updated Assignment"
    assert res_patch.json()["deadline"]["course"] == "CSC-201"

    # Toggle
    res_tog = client.post(f"/api/v2/deadlines/{dl_id}/toggle")
    assert res_tog.status_code == 200

    # Delete
    res_del = client.delete(f"/api/v2/deadlines/{dl_id}")
    assert res_del.status_code == 200


def test_contest_and_inbox_dual_sync_to_calendar(client):
    # 1. Adding a contest deadline automatically creates a timetable calendar event
    contest_payload = {
        "title": "Codeforces Round Test 999",
        "course": "CODEFORCES",
        "due_date": "2026-12-10T20:05:00+05:30",
        "type": "contest",
        "add_to_calendar": True,
        "duration_minutes": 120,
        "event_url": "https://codeforces.com/contests",
    }
    res_c = client.post("/api/v2/deadlines", json=contest_payload)
    assert res_c.status_code == 200
    c_body = res_c.json()
    dl_id = c_body["deadline"]["id"]
    cal_ev = c_body.get("calendar_event")
    assert cal_ev is not None
    assert cal_ev["title"] == "Codeforces Round Test 999"
    assert cal_ev["category"] == "contest"
    assert cal_ev["event_date"] == "2026-12-10"
    assert cal_ev["start_minutes"] == 20 * 60 + 5
    assert cal_ev["end_minutes"] == 22 * 60 + 5

    # Verify it appears in /api/v2/timetable for that week
    tt_res = client.get("/api/v2/timetable?week_start=2026-12-07").json()
    assert any(ev["id"] == cal_ev["id"] for ev in tt_res["events"])

    # Clean up contest deadline and timetable event
    client.delete(f"/api/v2/deadlines/{dl_id}")
    client.delete(f"/api/v2/timetable/events/{cal_ev['id']}")

    # 2. Saving an inbox item adds to BOTH deadlines and timetable calendar
    from v2.backend.services.db import db_save_inbox_item

    item_id = "inbox-dual-sync-test"
    db_save_inbox_item(
        {
            "id": item_id,
            "msg_id": "msg-dual-sync-test@example.com",
            "subject": "CSC-203 Quiz 2",
            "sender": "prof@iitr.ac.in",
            "snippet": "Quiz at 15:00",
            "guessed_date": "2026-12-11T15:00:00+05:30",
            "course": "CSC-203",
            "category": "exam",
            "status": "pending",
        }
    )

    res_inb = client.post(
        f"/api/v2/inbox/{item_id}/save",
        json={"title": "CSC-203 Quiz 2", "course": "CSC-203", "due_date": "2026-12-11T15:00:00+05:30"},
    )
    assert res_inb.status_code == 200
    inb_body = res_inb.json()
    assert inb_body["deadline"]["title"] == "CSC-203 Quiz 2"
    inb_ev = inb_body.get("calendar_event")
    assert inb_ev is not None
    assert inb_ev["event_date"] == "2026-12-11"
    assert inb_ev["start_minutes"] == 15 * 60
    assert inb_ev["end_minutes"] == 16 * 60
    assert inb_ev["category"] == "exam"

    tt_res2 = client.get("/api/v2/timetable?week_start=2026-12-07").json()
    assert any(ev["id"] == inb_ev["id"] for ev in tt_res2["events"])

    # Clean up
    client.delete(f"/api/v2/deadlines/{inb_body['deadline']['id']}")
    client.delete(f"/api/v2/timetable/events/{inb_ev['id']}")


def test_courses_patch(client):
    res_create = client.post(
        "/api/v2/courses",
        json={"code": "TST-101", "name": "Test Course", "url": "https://example.com"},
    )
    assert res_create.status_code == 200
    res_patch = client.patch(
        "/api/v2/courses/TST-101",
        json={"name": "Updated Test Course", "url": "https://example.com/v2"},
    )
    assert res_patch.status_code == 200
    assert res_patch.json()["course"]["name"] == "Updated Test Course"
    res_del = client.delete("/api/v2/courses/TST-101")
    assert res_del.status_code == 200
    res_empty = client.get("/api/v2/courses")
    assert res_empty.status_code == 200
    assert "TST-101" not in res_empty.json()["courses"]
    assert res_empty.json()["courses"] == {}


def test_arena_endpoints(client):
    # Mental Math Mastery
    res_math = client.get("/api/v2/math/mastery")
    assert res_math.status_code == 200
    math_data = res_math.json()
    assert "universe_sizes" in math_data
    assert math_data["universe_sizes"]["easy"] == 64
    assert math_data["universe_sizes"]["tables12"] == 121

    # Typing Snippets
    res_typ = client.get("/api/v2/typing/snippets")
    assert res_typ.status_code == 200
    assert "snippets" in res_typ.json()

    # Quant Puzzles
    res_puz = client.get("/api/v2/puzzles/daily")
    assert res_puz.status_code == 200
    assert "puzzle" in res_puz.json()

    # Daily Quote
    res_q = client.get("/api/v2/quote/daily")
    assert res_q.status_code == 200
    assert "text" in res_q.json()["quote"]


def test_vault_tree_endpoint(client):
    res = client.get("/api/v2/vault/tree")
    assert res.status_code == 200
    tree_data = res.json()
    assert "tier" in tree_data
    assert "tree" in tree_data
    assert "spool_count" in tree_data


def test_websocket_live_ping_pong(client):
    with client.websocket_connect("/ws/live") as ws:
        # Initial vitals telemetry received on connect
        init_data = json.loads(ws.receive_text())
        assert init_data["type"] == "telemetry"
        assert init_data["channel"] == "vitals"

        # Send ping
        ws.send_text(json.dumps({"action": "ping", "ts": 1234567}))
        pong_data = json.loads(ws.receive_text())
        assert pong_data["type"] == "pong"
        assert pong_data["client_ts"] == 1234567


def test_clean_html_to_text_strips_style_and_script():
    from v2.backend.services.inbox import _clean_html_to_text

    raw_html = """
    <html>
      <head><style>@media only screen and (max-width:600px){ .x { color: red; } }</style></head>
      <body>
        <script>alert('ignore');</script>
        <!-- hidden comment -->
        <p>Submission due <strong>Dec 16, 23:59 IST</strong>.</p>
      </body>
    </html>
    """
    cleaned = _clean_html_to_text(raw_html)
    assert "@media" not in cleaned
    assert "color: red" not in cleaned
    assert "alert(" not in cleaned
    assert "hidden comment" not in cleaned
    assert "Submission due Dec 16, 23:59 IST ." in cleaned


def test_digest_preview_matches_iso_deadlines_and_contests(client, monkeypatch):
    from datetime import datetime, timedelta
    from v2.backend.core.timeutil import IST
    from v2.backend.services import digest as digest_svc

    tomorrow_iso = (datetime.now(IST) + timedelta(days=2)).strftime("%Y-%m-%dT23:59:00+05:30")
    dl_res = client.post(
        "/api/v2/deadlines",
        json={"title": "Digest ISO Deadline", "due_date": tomorrow_iso},
    )
    assert dl_res.status_code == 200

    future_ts = int((datetime.now(IST) + timedelta(days=1)).timestamp())
    monkeypatch.setattr(
        digest_svc,
        "get_contest_data",
        lambda: {
            "contests": [
                {"id": "cf_1", "name": "CF Mock Round", "start_epoch": future_ts, "start_time_ist": "Tomorrow 20:05"}
            ]
        },
    )

    res = client.get("/api/v2/digest/preview")
    assert res.status_code == 200
    d = res.json()["digest"]
    titles = [x["title"] for x in d["upcoming"]["deadlines"]]
    contest_names = [c["name"] for c in d["upcoming"]["contests"]]
    assert "Digest ISO Deadline" in titles
    assert "CF Mock Round" in contest_names


def test_timer_session_completes_linked_task(client):
    dl_res = client.post(
        "/api/v2/deadlines",
        json={"title": "Focus Linked Task", "due_date": "2026-12-20"},
    )
    assert dl_res.status_code == 200
    task_id = dl_res.json()["deadline"]["id"]

    sess_res = client.post(
        "/api/v2/timer/sessions",
        json={
            "id": "test_linked_focus_1",
            "label": "Focus Linked Task",
            "duration_ms": 1500000,
            "mode": "focus",
            "task_id": task_id,
            "complete_task": True,
        },
    )
    assert sess_res.status_code == 200
    body = sess_res.json()
    assert body["task_completed"] is True
    assert body["session"]["task_id"] == task_id

    list_res = client.get("/api/v2/deadlines")
    assert list_res.status_code == 200
    matched = [d for d in list_res.json()["deadlines"] if d["id"] == task_id]
    assert len(matched) == 1
    assert matched[0]["completed"] is True
