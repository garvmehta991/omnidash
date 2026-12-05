"""Tier 1 Feature Coverage — F11: PostgreSQL Migration Parity & Live v1 Isolation (5 tests)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx

from v2.tests.e2e.conftest import REPO_ROOT, _compute_v1_baseline, to_asyncpg_dsn
from v2.tests.e2e.helpers import fixtures_data
from v2.tests.e2e.tier1 import now_ist


def _to_psycopg_url(e2e_db_url: str) -> str:
    if e2e_db_url.startswith("postgresql+asyncpg://"):
        return "postgresql+psycopg://" + e2e_db_url[len("postgresql+asyncpg://") :]
    return e2e_db_url


def _make_synthetic_sqlite_and_runtime(root: Path) -> tuple[Path, Path]:
    """Create an isolated SQLite DB (all 14 tables) and runtime JSONs in tmp_path."""
    runtime_dir = root / "runtime"
    (runtime_dir / "typing").mkdir(parents=True, exist_ok=True)
    db_path = runtime_dir / "omnidash.db"

    now_iso = now_ist().isoformat()
    today_iso = now_ist().date().isoformat()
    now_ms = int(now_ist().timestamp() * 1000)

    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE timer_sessions (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                duration_ms INTEGER NOT NULL,
                timestamp INTEGER NOT NULL
            );
            CREATE TABLE deadlines (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                course TEXT,
                due_date TEXT NOT NULL,
                completed INTEGER DEFAULT 0,
                completed_at TEXT
            );
            CREATE TABLE courses (
                code TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                url TEXT NOT NULL,
                base_attended INTEGER DEFAULT 0,
                base_missed INTEGER DEFAULT 0
            );
            CREATE TABLE course_attendance (
                id TEXT PRIMARY KEY,
                course_code TEXT NOT NULL,
                date TEXT NOT NULL,
                slot_id TEXT NOT NULL,
                status TEXT DEFAULT 'attended',
                notes TEXT DEFAULT '',
                timestamp INTEGER NOT NULL
            );
            CREATE TABLE ritual_history (
                date TEXT PRIMARY KEY,
                math INTEGER DEFAULT 0,
                prob INTEGER DEFAULT 0,
                cp INTEGER DEFAULT 0,
                course INTEGER DEFAULT 0,
                completed INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE system_config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE inbox_items (
                id TEXT PRIMARY KEY,
                msg_id TEXT UNIQUE NOT NULL,
                subject TEXT NOT NULL,
                sender TEXT,
                snippet TEXT,
                guessed_date TEXT,
                course TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                body TEXT,
                category TEXT DEFAULT 'academic',
                confidence TEXT DEFAULT 'medium',
                html_body TEXT,
                attachments TEXT DEFAULT '[]'
            );
            CREATE TABLE inbox_tokens (
                id TEXT PRIMARY KEY,
                access_token TEXT NOT NULL,
                refresh_token TEXT,
                token_expiry TEXT,
                scopes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE mastered_puzzles (
                puzzle_id TEXT PRIMARY KEY,
                title TEXT DEFAULT '',
                mastered_at TEXT NOT NULL,
                timestamp INTEGER NOT NULL
            );
            CREATE TABLE daily_quotes_history (
                date TEXT PRIMARY KEY,
                text TEXT NOT NULL,
                author TEXT NOT NULL,
                source TEXT NOT NULL,
                timestamp INTEGER NOT NULL
            );
            CREATE TABLE quick_notes (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                timestamp INTEGER NOT NULL
            );
            CREATE TABLE pending_vault_ops (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                operation TEXT NOT NULL,
                rel_path TEXT NOT NULL,
                content BLOB,
                target_rel_path TEXT,
                created_at TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                retry_count INTEGER DEFAULT 0,
                last_error TEXT
            );
            CREATE TABLE vault_fts (
                path TEXT NOT NULL,
                title TEXT NOT NULL,
                scope TEXT NOT NULL,
                content TEXT NOT NULL
            );
            CREATE TABLE vault_fts_meta (
                path TEXT PRIMARY KEY,
                mtime REAL NOT NULL,
                indexed_at REAL NOT NULL
            );
            """
        )
        conn.execute(
            "INSERT INTO timer_sessions VALUES (?, ?, ?, ?)",
            ("ts-e2e-1", "Migrated Focus", 1500000, now_ms),
        )
        conn.execute(
            "INSERT INTO deadlines VALUES (?, ?, ?, ?, ?, ?)",
            ("dl-e2e-1", "Migrated Deadline", "CSC-201", now_iso, 0, None),
        )
        conn.execute(
            "INSERT INTO courses VALUES (?, ?, ?, ?, ?)",
            ("CSC-201", "COA", "https://iitr.ac.in/csc201", 10, 1),
        )
        conn.execute(
            "INSERT INTO course_attendance VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("att-e2e-1", "CSC-201", today_iso, "mon-1", "attended", "", now_ms),
        )
        conn.execute(
            "INSERT INTO ritual_history VALUES (?, ?, ?, ?, ?, ?, ?)",
            (today_iso, 1, 0, 1, 0, 0, now_iso),
        )
        conn.execute(
            "INSERT INTO system_config VALUES (?, ?)",
            ("email_imap_config", json.dumps({"email": "u@iitr.ac.in", "app_password": "synthetic-secret"})),
        )
        conn.execute(
            "INSERT INTO inbox_items VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "inb-1",
                "<msg-1@iitr.ac.in>",
                "Lab Notice",
                "ta@iitr.ac.in",
                "Lab at 2 PM",
                now_iso,
                "CSC-201",
                "pending",
                now_iso,
                now_iso,
                "Lab body",
                "academic",
                "high",
                "<p>Lab</p>",
                "[]",
            ),
        )
        conn.execute(
            "INSERT INTO inbox_tokens VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("tok-1", "acc-synthetic", "ref-synthetic", now_iso, "read", now_iso, now_iso),
        )
        conn.execute(
            "INSERT INTO mastered_puzzles VALUES (?, ?, ?, ?)",
            ("puz-1", "Coin Flip", now_iso, now_ms),
        )
        conn.execute(
            "INSERT INTO daily_quotes_history VALUES (?, ?, ?, ?, ?)",
            (today_iso, "Stay sharp.", "E2E", "curated", now_ms),
        )
        conn.execute(
            "INSERT INTO quick_notes VALUES (?, ?, ?, ?)",
            ("qn-1", "Synthetic quick note", now_iso, now_ms),
        )
        conn.execute(
            "INSERT INTO pending_vault_ops (id, operation, rel_path, content, target_rel_path, created_at, status, retry_count, last_error) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (1, "upload", "note.txt", b"hello", None, now_iso, "pending", 0, None),
        )
        conn.execute(
            "INSERT INTO vault_fts VALUES (?, ?, ?, ?)",
            ("note.txt", "Note", "vault", "eigenvalue synthetic doc"),
        )
        conn.execute(
            "INSERT INTO vault_fts_meta VALUES (?, ?, ?)",
            ("note.txt", 1700000000.0, 1700000001.0),
        )
        conn.commit()
    finally:
        conn.close()

    (runtime_dir / "math_mastery.json").write_text(
        json.dumps({"activeMode": "easy", "modes": {"easy": {"mastered": {"2x2": 1}, "lap": 1}}}),
        encoding="utf-8",
    )
    (runtime_dir / "typing" / "stats.json").write_text(
        json.dumps({"bestWpm": 92.0, "runs": 3}),
        encoding="utf-8",
    )
    (runtime_dir / "config.json").write_text(
        json.dumps({"display_name": "E2E Migrated User", "handles": {"codeforces": "e2e_cf"}}),
        encoding="utf-8",
    )
    return db_path, runtime_dir


def _count_migrated_tables(db_url: str) -> dict[str, int]:
    import psycopg

    tables = (
        "timer_sessions",
        "deadlines",
        "courses",
        "course_attendance",
        "ritual_history",
        "system_config",
        "inbox_items",
        "inbox_tokens",
        "mastered_puzzles",
        "daily_quotes_history",
        "quick_notes",
        "pending_vault_ops",
        "vault_search_docs",
        "vault_fts_meta",
        "app_state_kv",
    )
    with psycopg.connect(to_asyncpg_dsn(db_url)) as conn:
        with conn.cursor() as cur:
            counts: dict[str, int] = {}
            for tbl in tables:
                cur.execute(f'SELECT COUNT(*) FROM "{tbl}"')
                row = cur.fetchone()
                counts[tbl] = int(row[0]) if row else 0
            return counts


def _migration_subprocess_env(e2e_db_url: str, tmp_path: Path) -> dict[str, str]:
    import base64

    fernet_key = base64.urlsafe_b64encode(
        hashlib.sha256(b"omnidash-e2e-test-fernet-key").digest()
    ).decode("ascii")
    env = os.environ.copy()
    env.update(
        {
            "PYTHONPATH": str(REPO_ROOT),
            "OMNIDASH_V2_ENV_FILE": str(tmp_path / "empty.env"),
            "OMNIDASH_V2_FERNET_KEY": fernet_key,
            "OMNIDASH_V2_DATABASE_URL": e2e_db_url,
            "OMNIDASH_TEST_DATABASE_URL": e2e_db_url,
        }
    )
    (tmp_path / "empty.env").write_text("", encoding="utf-8")
    return env


def test_t1_f11_01_pre_migration_backup_creation_and_checksum_verification(
    tmp_path: Path,
) -> None:
    """T1-F11-01: backup_data.py --verify creates snapshot MANIFEST.json and validates SHA-256."""
    _, runtime_dir = _make_synthetic_sqlite_and_runtime(tmp_path)
    local_vault = tmp_path / "local_vault"
    ext_vault = tmp_path / "ext_vault"
    backup_root = tmp_path / "backups"
    ext_backup_root = tmp_path / "ext_backups"
    local_vault.mkdir()
    ext_vault.mkdir()
    (local_vault / "sample.md").write_text("# Sample\n", encoding="utf-8")

    runner = (
        "import sys; from pathlib import Path; "
        "import scripts.backup_data as bd; "
        f"bd.RUNTIME_DIR = Path({str(runtime_dir)!r}); "
        f"bd.LOCAL_VAULT_DIR = Path({str(local_vault)!r}); "
        f"bd.EXTERNAL_VAULT_DIR = Path({str(ext_vault)!r}); "
        f"bd.DEFAULT_BACKUP_ROOT = Path({str(backup_root)!r}); "
        f"bd.EXTERNAL_BACKUP_ROOT = Path({str(ext_backup_root)!r}); "
        f"snap = bd.create_snapshot(backup_root=Path({str(backup_root)!r}), mirror_external=False, external_root=Path({str(ext_backup_root)!r})); "
        "ok = bd.verify_snapshot(snap); "
        "print(f'Checksum verification: {\"PASSED\" if ok else \"FAILED\"}'); "
        "sys.exit(0 if ok else 1)"
    )
    proc = subprocess.run(
        [sys.executable, "-c", runner],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Backup failed:\n{proc.stdout}\n{proc.stderr}"
    assert "Checksum verification: PASSED" in proc.stdout

    manifests = list(backup_root.glob("snapshot_*/MANIFEST.json"))
    assert len(manifests) == 1
    manifest = json.loads(manifests[0].read_text(encoding="utf-8"))
    assert manifest["file_count"] >= 4
    assert manifest["table_counts"]["timer_sessions"] == 1


def test_t1_f11_02_idempotent_sqlite_json_to_postgres_etl(
    tmp_path: Path,
    e2e_server: dict[str, Any],
    e2e_db_url: str,
) -> None:
    """T1-F11-02: Running migrate_to_postgres.py twice produces 0 duplicate rows in omnidash_test."""
    _ = e2e_server  # ensures Alembic migrations + isolated test DB are initialized
    db_path, runtime_dir = _make_synthetic_sqlite_and_runtime(tmp_path)
    env = _migration_subprocess_env(e2e_db_url, tmp_path)
    pg_url = _to_psycopg_url(e2e_db_url)
    cmd = [
        sys.executable,
        str(REPO_ROOT / "v2" / "scripts" / "migrate_to_postgres.py"),
        "--sqlite-path",
        str(db_path),
        "--runtime-dir",
        str(runtime_dir),
        "--database-url",
        pg_url,
    ]

    run1 = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, check=False)
    assert run1.returncode == 0, f"Migration run 1 failed:\n{run1.stdout}\n{run1.stderr}"
    counts1 = _count_migrated_tables(e2e_db_url)

    run2 = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, check=False)
    assert run2.returncode == 0, f"Migration run 2 failed:\n{run2.stdout}\n{run2.stderr}"
    counts2 = _count_migrated_tables(e2e_db_url)

    assert counts1 == counts2
    assert counts2["timer_sessions"] == 1
    assert counts2["app_state_kv"] == 3


def test_t1_f11_03_automated_row_count_and_record_parity_verification(
    tmp_path: Path,
    e2e_server: dict[str, Any],
    e2e_db_url: str,
) -> None:
    """T1-F11-03: verify_migration_parity.py exits 0 with 100% row and record parity."""
    _ = e2e_server
    db_path, runtime_dir = _make_synthetic_sqlite_and_runtime(tmp_path)
    env = _migration_subprocess_env(e2e_db_url, tmp_path)
    pg_url = _to_psycopg_url(e2e_db_url)

    mig = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "v2" / "scripts" / "migrate_to_postgres.py"),
            "--sqlite-path",
            str(db_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            pg_url,
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert mig.returncode == 0, f"Migration failed:\n{mig.stdout}\n{mig.stderr}"

    ver = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "v2" / "scripts" / "verify_migration_parity.py"),
            "--sqlite-path",
            str(db_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            pg_url,
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ver.returncode == 0, f"Parity verifier failed:\n{ver.stdout}\n{ver.stderr}"


def test_t1_f11_04_runtime_isolation_from_live_v1_data_directory(
    api_client: httpx.Client,
    e2e_server: dict[str, Any],
    v1_baseline_checksums: dict[str, str],
) -> None:
    """T1-F11-04: v2 writes stay inside isolated temp dirs and leave live v1 data/runtime untouched."""
    v1_runtime = (REPO_ROOT / "data" / "runtime").resolve()
    assert not Path(e2e_server["data_dir"]).resolve().is_relative_to(v1_runtime)

    assert api_client.post("/api/v2/timetable/events", json=fixtures_data.make_timetable_event()).status_code in (200, 201)
    assert api_client.post("/api/v2/profile/edit", json={"display_name": "Iso Check"}).status_code == 200
    assert api_client.post("/api/v2/timer/sessions", json=fixtures_data.make_timer_session()).status_code in (200, 201)
    assert api_client.post("/api/v2/deadlines", json=fixtures_data.make_deadline()).status_code in (200, 201)
    assert api_client.post(
        "/api/v2/vault/upload",
        files={"file": ("iso.txt", b"isolated\n", "text/plain")},
        data={"folder": ""},
    ).status_code in (200, 201)

    current_baseline = _compute_v1_baseline()
    assert current_baseline == v1_baseline_checksums


def test_t1_f11_05_live_v1_healthz_and_vault_untouched(
    v1_baseline_checksums: dict[str, str],
) -> None:
    """T1-F11-05: Live v1 (:5000/healthz) remains alive and data/runtime + user_vault unchanged."""
    resp = httpx.get("http://127.0.0.1:5000/healthz", timeout=3.0)
    assert resp.status_code == 200, f"Live v1 healthz failed: {resp.status_code} {resp.text}"
    assert _compute_v1_baseline() == v1_baseline_checksums
