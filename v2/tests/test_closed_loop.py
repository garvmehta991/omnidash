"""
Integration tests for the Closed-Loop Architecture features in OmniDash v2:
  1. SM-2 Spaced Repetition for Quant Puzzles + 10-Min Daily Warmup bundle
  2. Vault <-> Courses & Projects Workspace Context + Allowlisted Symlinks + TODO toggling
  3. Semester 2.2 Courses Auto-Setup + Shorthand Aliases
  4. Sunday Weekly Review (`hours_by_course`, `habits`, `solved_problems`) & Dual-Sync Rollover
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import time

from fastapi.testclient import TestClient
import pytest

from v2.backend.core.config import get_settings
from v2.backend.core.timeutil import IST
from v2.backend.main import app
from v2.backend.services.db import init_db


@pytest.fixture(scope="module")
def client():
    init_db(force=True)
    with TestClient(app, headers={"Origin": "http://testserver"}) as test_client:
        yield test_client


def test_sm2_puzzle_review_and_daily_warmup(client, monkeypatch):
    from v2.backend.core.config import settings
    from v2.backend.services import puzzles as puzzles_svc

    real_seed = Path(__file__).resolve().parent.parent / "data" / "seed" / "quant_puzzles.json"
    if real_seed.is_file():
        monkeypatch.setattr(settings, "PUZZLES_FILE", str(real_seed))
        monkeypatch.setattr(puzzles_svc, "_cached_puzzles", [])
        monkeypatch.setattr(puzzles_svc, "_last_mtime", 0.0)

    due_res = client.get("/api/v2/puzzles/due", params={"limit": 3})
    assert due_res.status_code == 200
    due_body = due_res.json()
    assert len(due_body["due"]) == 3
    first = due_body["due"][0]
    assert first["srs"]["is_new"] is True
    assert "good" in first["srs"]["preview_intervals"]

    # Rate Good (quality=4) -> interval 1d -> next_review_at in future -> leaves due queue
    rev1 = client.post(
        f"/api/v2/puzzles/{first['id']}/review",
        json={"quality": 4, "title": first["title"]},
    )
    assert rev1.status_code == 200
    r1_data = rev1.json()["review"]
    assert r1_data["interval_days"] == 1
    assert r1_data["repetitions"] == 1
    assert rev1.json()["xp_awarded"] == 15

    # Rate Good a second time -> SM-2 interval jumps to 6d
    rev2 = client.post(
        f"/api/v2/puzzles/{first['id']}/review",
        json={"quality": 4, "title": first["title"]},
    )
    assert rev2.status_code == 200
    assert rev2.json()["review"]["interval_days"] == 6
    assert rev2.json()["review"]["repetitions"] == 2

    # Rate Again (quality=1) -> repetitions reset to 0, re-queued in 10 min (interval_days=0)
    rev_again = client.post(
        f"/api/v2/puzzles/{first['id']}/review",
        json={"quality": 1, "title": first["title"]},
    )
    assert rev_again.status_code == 200
    assert rev_again.json()["review"]["repetitions"] == 0
    assert rev_again.json()["review"]["interval_days"] == 0

    # Daily warmup returns math_facts + puzzles + 600s duration
    client.post(
        "/api/v2/math/mastery",
        json={
            "activeMode": "zetamac_mul",
            "modes": {
                "zetamac_mul": {
                    "lap": 1,
                    "mastered": {"14×17": {"time": 4.2}},
                    "struggled": {"19×13": {"count": 3, "time": 5.1}},
                    "lapHistory": [],
                }
            },
        },
    )
    warmup = client.get("/api/v2/warmup/daily", params={"math_limit": 6, "puzzle_limit": 2})
    assert warmup.status_code == 200
    wb = warmup.json()
    assert wb["duration_seconds"] == 600
    assert len(wb["math_facts"]) == 6
    assert any(f["answer"] == 247 and f["source"] == "struggled" for f in wb["math_facts"])
    assert len(wb["puzzles"]) == 2


def test_vault_workspace_linked_roots_and_todo_toggle(client, tmp_path):
    ext_dir = tmp_path / "gdrive_sync" / "Class Work" / "2.2" / "CSC-204"
    ext_dir.mkdir(parents=True)
    (ext_dir / "README.md").write_text("# Operating Systems\nVirtual memory notes.\n", encoding="utf-8")
    (ext_dir / "TODO.md").write_text("- [ ] Read OSTEP Ch 14\n- [x] Finish fork lab\n", encoding="utf-8")

    # Also test vault symlink -> external dir is blocked BEFORE allowlisting
    settings = get_settings()
    vault_link = Path(settings.EXTERNAL_VAULT_DIR) / "sem22_os_link"
    if vault_link.exists() or vault_link.is_symlink():
        vault_link.unlink()
    vault_link.symlink_to(ext_dir)

    try:
        # Un-allowlisted direct path and symlink must fail with 403
        blocked_direct = client.get(
            "/api/v2/vault/workspace-context",
            params={"path": str(ext_dir)},
        )
        assert blocked_direct.status_code == 403

        blocked_sym = client.get(
            "/api/v2/vault/workspace-context",
            params={"path": "sem22_os_link"},
        )
        assert blocked_sym.status_code == 403

        # Reject forbidden OS prefixes like /etc
        bad_root = client.put("/api/v2/vault/linked-roots", json={"roots": ["/etc"]})
        assert bad_root.status_code == 422

        # Allowlist parent gdrive_sync root
        ok_root = client.put(
            "/api/v2/vault/linked-roots",
            json={"roots": [str(tmp_path / "gdrive_sync")]},
        )
        assert ok_root.status_code == 200, ok_root.text

        # Both symlinked Vault path and direct allowlisted path now return workspace context
        ctx_res = client.get(
            "/api/v2/vault/workspace-context",
            params={"path": "sem22_os_link"},
        )
        assert ctx_res.status_code == 200
        ctx = ctx_res.json()
        assert ctx["primary_doc"]["name"] == "README.md"
        assert "Virtual memory" in ctx["primary_doc"]["content"]
        assert len(ctx["todos"]) == 2
        assert ctx["todos"][0]["checked"] is False

        # Toggle first checkbox -> updates file on disk
        toggled = client.patch(
            "/api/v2/vault/workspace-todo",
            json={"path": str(ext_dir), "file": "TODO.md", "line": 1, "checked": True},
        )
        assert toggled.status_code == 200
        assert toggled.json()["checked"] is True
        assert "- [x] Read OSTEP Ch 14" in (ext_dir / "TODO.md").read_text(encoding="utf-8")

        # Workspace file reader works cleanly
        file_res = client.get(
            "/api/v2/vault/workspace-file",
            params={"root": str(ext_dir), "rel": "README.md"},
        )
        assert file_res.status_code == 200
        assert "Operating Systems" in file_res.json()["content"]
    finally:
        if vault_link.exists() or vault_link.is_symlink():
            vault_link.unlink()
        client.put("/api/v2/vault/linked-roots", json={"roots": []})


def test_semester_2_2_import_and_course_project_vault_paths(client, tmp_path):
    sem_res = client.post("/api/v2/courses/import-semester-2-2")
    assert sem_res.status_code == 200
    body = sem_res.json()
    for code in ("BEE-102", "CSC-202", "CSC-204", "CSC-206", "DAI-101", "MAO-101"):
        assert code in body["courses"]
    assert "os" in body["aliases"]["CSC-204"]

    # Attach a Vault folder to CSC-204
    patch_res = client.patch(
        "/api/v2/courses/CSC-204",
        json={"vault_path": "Courses/CSC-204"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["course"]["vault_path"] == "Courses/CSC-204"

    # Project with vault_path persistence
    proj_dir = tmp_path / "my_proj"
    proj_dir.mkdir()
    client.put("/api/v2/vault/linked-roots", json={"roots": [str(proj_dir)]})
    try:
        create_proj = client.post(
            "/api/v2/projects",
            json={
                "name": "Closed Loop App",
                "url": "https://example.com",
                "vault_path": str(proj_dir),
            },
        )
        assert create_proj.status_code == 201
        proj = create_proj.json()["project"]
        assert proj["vault_path"] == str(proj_dir.resolve())

        listed = client.get("/api/v2/projects").json()["projects"]
        found = next(p for p in listed if p["id"] == proj["id"])
        assert found["vault_path"] == str(proj_dir.resolve())
        client.delete(f"/api/v2/projects/{proj['id']}")
    finally:
        client.put("/api/v2/vault/linked-roots", json={"roots": []})
        for code in ("BEE-102", "CSC-202", "CSC-204", "CSC-206", "DAI-101", "MAO-101"):
            client.delete(f"/api/v2/courses/{code}")


def test_sunday_review_hours_breakdown_and_task_rollover_dual_sync(client):
    client.post("/api/v2/courses", json={"code": "CSC-204", "name": "Operating Systems", "url": ""})
    # Log a focus timer tied to CSC-204
    sess_res = client.post(
        "/api/v2/timer/sessions",
        json={
            "label": "OS Lecture Notes",
            "duration_ms": 45 * 60 * 1000,
            "timestamp": int(time.time() * 1000),
            "mode": "course",
            "course_code": "CSC-204",
        },
    )
    assert sess_res.status_code == 200

    # Create an overdue unfinished deadline with calendar event synced
    yesterday = (datetime.now(IST) - timedelta(days=1)).strftime("%Y-%m-%d")
    dl_res = client.post(
        "/api/v2/deadlines",
        json={
            "title": "Rollover OSTEP Lab",
            "course": "CSC-204",
            "due_date": yesterday,
            "add_to_calendar": True,
        },
    )
    assert dl_res.status_code == 200
    dl_id = dl_res.json()["deadline"]["id"]

    # Check enhanced digest preview
    preview = client.get("/api/v2/digest/preview")
    assert preview.status_code == 200
    digest = preview.json()["digest"]
    assert any(b.get("course_code") == "CSC-204" for b in digest["hours_by_course"])
    assert "puzzles_reviewed_7d" in digest["solved_problems"]
    assert any(t["id"] == dl_id for t in digest["unfinished_tasks"])

    # Roll over unfinished task by +7 days and verify BOTH deadline & timetable_event move
    roll_res = client.post(
        "/api/v2/digest/rollover",
        json={"deadline_ids": [dl_id], "shift_days": 7},
    )
    assert roll_res.status_code == 200
    rb = roll_res.json()
    assert rb["count"] == 1
    expected_date = (datetime.strptime(yesterday, "%Y-%m-%d").date() + timedelta(days=7)).strftime(
        "%Y-%m-%d"
    )
    assert rb["updated"][0]["deadline"]["due_date"] == expected_date
    assert rb["updated"][0]["calendar_synced"] is True

    # Confirm timetable event date updated in /api/v2/timetable (shifted into next week!)
    tt_res = client.get("/api/v2/timetable", params={"week_start": expected_date})
    assert tt_res.status_code == 200
    matched_events = [
        ev for ev in tt_res.json()["events"] if ev["id"] == f"tt-dl-{dl_id}"
    ]
    assert len(matched_events) == 1
    assert matched_events[0]["event_date"] == expected_date
    client.delete("/api/v2/courses/CSC-204")
