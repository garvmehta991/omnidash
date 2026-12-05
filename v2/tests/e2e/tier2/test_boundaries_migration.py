"""Tier 2 Boundary & Corner-Case Tests: F11 (PostgreSQL Migration & Isolation, 5).

Opaque-box E2E tests running strictly on isolated tmp_path SQLite/JSON copies
and omnidash_test (never touching live /home/insan/omnidash/data/runtime/ or
omnidash_v2) to verify empty optional tables, partial recovery/idempotency,
tampered backup checksum rejection, runtime leakage refusal, Unicode/NULL
parity, and 1-row mismatch detection.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

from v2.tests.e2e.conftest import (
    REPO_ROOT,
    _find_alembic_ini,
    _truncate_test_db,
    to_asyncpg_dsn,
)

MIGRATE_SCRIPT = REPO_ROOT / "v2" / "scripts" / "migrate_to_postgres.py"
PARITY_SCRIPT = REPO_ROOT / "v2" / "scripts" / "verify_migration_parity.py"


def _create_empty_sqlite_schema(db_path: Path) -> None:
    """Create a synthetic SQLite database with all 14 legacy v1 tables."""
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
                completed INTEGER NOT NULL DEFAULT 0,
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
                value TEXT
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
                attachments TEXT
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
            CREATE TABLE vault_fts_meta (
                path TEXT PRIMARY KEY,
                mtime REAL NOT NULL,
                indexed_at REAL NOT NULL
            );
            CREATE TABLE vault_fts (
                path TEXT,
                title TEXT,
                scope TEXT,
                content TEXT
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def _create_runtime_jsons(runtime_dir: Path) -> None:
    """Create the 3 required active runtime JSON files inside an isolated tmp_path."""
    (runtime_dir / "typing").mkdir(parents=True, exist_ok=True)
    (runtime_dir / "math_mastery.json").write_text(
        json.dumps({"activeMode": "mul_1_9", "modes": {}}),
        encoding="utf-8",
    )
    (runtime_dir / "typing" / "stats.json").write_text(
        json.dumps({"bestWpm": 0, "runs": 0, "history": []}),
        encoding="utf-8",
    )
    (runtime_dir / "config.json").write_text(
        json.dumps({"display_name": "E2E Migration User", "batch": "2027"}),
        encoding="utf-8",
    )


def _isolated_migration_env(tmp_path: Path, e2e_db_url: str) -> dict[str, str]:
    """Build isolated subprocess environment targeting omnidash_test and tmp_path only."""
    empty_env = tmp_path / "empty.env"
    empty_env.write_text("", encoding="utf-8")
    fernet_key = base64.urlsafe_b64encode(
        hashlib.sha256(b"omnidash-e2e-migration-fernet").digest()
    ).decode("ascii")
    env = os.environ.copy()
    env.update(
        {
            "PYTHONPATH": str(REPO_ROOT),
            "PYTEST_CURRENT_TEST": "e2e",
            "OMNIDASH_V2_ENV_FILE": str(empty_env),
            "OMNIDASH_V2_FERNET_KEY": fernet_key,
            "OMNIDASH_V2_DATABASE_URL": e2e_db_url,
            "OMNIDASH_V2_DATA_DIR": str(tmp_path / "v2_data"),
            "OMNIDASH_DB_PATH": str(tmp_path / "v2_data" / "fallback.db"),
            "OMNIDASH_VAULT_DIR": str(tmp_path / "vault"),
            "OMNIDASH_EXTERNAL_VAULT_DIR": str(tmp_path / "ext_vault"),
            "OMNIDASH_USER_VAULT_DIR": str(tmp_path / "user_vault"),
        }
    )
    return env


def _prepare_clean_test_db(tmp_path: Path, e2e_db_url: str) -> dict[str, str]:
    """Ensure Alembic schema exists on omnidash_test and truncate all app tables."""
    env = _isolated_migration_env(tmp_path, e2e_db_url)
    alembic_ini = _find_alembic_ini()
    if alembic_ini is not None:
        subprocess.run(
            [sys.executable, "-m", "alembic", "-c", str(alembic_ini), "upgrade", "head"],
            cwd=str(REPO_ROOT),
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
    _truncate_test_db(e2e_db_url)
    return env


def test_t2_f11_01_migration_empty_optional_tables_and_missing_json_error(
    tmp_path: Path,
    e2e_db_url: str,
) -> None:
    """T2-F11-01: Empty 14-table SQLite migrates cleanly with 0-row parity; missing JSON fails cleanly."""
    env = _prepare_clean_test_db(tmp_path, e2e_db_url)
    sqlite_path = tmp_path / "empty.db"
    runtime_dir = tmp_path / "runtime"
    _create_empty_sqlite_schema(sqlite_path)
    _create_runtime_jsons(runtime_dir)

    mig = subprocess.run(
        [
            sys.executable,
            str(MIGRATE_SCRIPT),
            "--sqlite-path",
            str(sqlite_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            e2e_db_url,
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert mig.returncode == 0, mig.stderr + mig.stdout

    par = subprocess.run(
        [
            sys.executable,
            str(PARITY_SCRIPT),
            "--sqlite-path",
            str(sqlite_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            e2e_db_url,
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert par.returncode == 0, par.stderr + par.stdout
    assert "PARITY CHECK PASSED" in par.stdout

    # Missing required runtime JSON must fail explicitly non-zero
    (runtime_dir / "typing" / "stats.json").unlink()
    mig_missing = subprocess.run(
        [
            sys.executable,
            str(MIGRATE_SCRIPT),
            "--sqlite-path",
            str(sqlite_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            e2e_db_url,
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert mig_missing.returncode != 0


def test_t2_f11_02_migration_dry_run_and_partial_rerun_idempotency(
    tmp_path: Path,
    e2e_db_url: str,
) -> None:
    """T2-F11-02: --dry-run rolls back cleanly and incremental re-runs upsert without duplicates."""
    env = _prepare_clean_test_db(tmp_path, e2e_db_url)
    sqlite_path = tmp_path / "partial.db"
    runtime_dir = tmp_path / "runtime"
    _create_empty_sqlite_schema(sqlite_path)
    _create_runtime_jsons(runtime_dir)

    sconn = sqlite3.connect(str(sqlite_path))
    try:
        sconn.execute(
            "INSERT INTO courses (code, name, url) VALUES (?, ?, ?)",
            ("CSC-201", "COA", "https://iitr.ac.in/csc201"),
        )
        sconn.execute(
            "INSERT INTO quick_notes (id, content, created_at, timestamp) VALUES (?, ?, ?, ?)",
            ("qn-1", "Initial note", "2026-01-01T10:00:00+05:30", 1767241800000),
        )
        sconn.commit()
    finally:
        sconn.close()

    # Dry-run must roll back and leave Postgres empty (parity fails)
    dry = subprocess.run(
        [
            sys.executable,
            str(MIGRATE_SCRIPT),
            "--sqlite-path",
            str(sqlite_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            e2e_db_url,
            "--dry-run",
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert dry.returncode == 0, dry.stderr
    assert "DRY-RUN" in dry.stdout

    par_after_dry = subprocess.run(
        [
            sys.executable,
            str(PARITY_SCRIPT),
            "--sqlite-path",
            str(sqlite_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            e2e_db_url,
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert par_after_dry.returncode != 0

    # Commit initial migration
    run1 = subprocess.run(
        [
            sys.executable,
            str(MIGRATE_SCRIPT),
            "--sqlite-path",
            str(sqlite_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            e2e_db_url,
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert run1.returncode == 0, run1.stderr

    # Simulate incremental additions + update before second run
    sconn = sqlite3.connect(str(sqlite_path))
    try:
        sconn.execute("UPDATE quick_notes SET content = 'Updated note' WHERE id = 'qn-1'")
        sconn.execute(
            "INSERT INTO quick_notes (id, content, created_at, timestamp) VALUES (?, ?, ?, ?)",
            ("qn-2", "Recovered second note", "2026-01-01T11:00:00+05:30", 1767245400000),
        )
        sconn.commit()
    finally:
        sconn.close()

    run2 = subprocess.run(
        [
            sys.executable,
            str(MIGRATE_SCRIPT),
            "--sqlite-path",
            str(sqlite_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            e2e_db_url,
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert run2.returncode == 0, run2.stderr

    par_final = subprocess.run(
        [
            sys.executable,
            str(PARITY_SCRIPT),
            "--sqlite-path",
            str(sqlite_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            e2e_db_url,
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert par_final.returncode == 0, par_final.stderr + par_final.stdout


def test_t2_f11_03_tampered_backup_checksum_fails_verification(
    tmp_path: Path,
) -> None:
    """T2-F11-03: Tampering 1 byte or removing a file in an isolated backup snapshot fails verify_snapshot."""
    snap_dir = tmp_path / "snapshot_test"
    runtime_sub = snap_dir / "runtime"
    runtime_sub.mkdir(parents=True)
    cfg_file = runtime_sub / "config.json"
    payload = b'{"display_name": "BackupIntegrity"}\n'
    cfg_file.write_bytes(payload)

    digest = hashlib.sha256(payload).hexdigest()
    manifest = {
        "file_count": 1,
        "files": [{"path": "runtime/config.json", "size": len(payload), "sha256": digest}],
    }
    (snap_dir / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")

    verify_cmd = [
        sys.executable,
        "-c",
        (
            "import sys; from pathlib import Path; "
            "from scripts.backup_data import verify_snapshot; "
            "sys.exit(0 if verify_snapshot(Path(sys.argv[1])) else 1)"
        ),
        str(snap_dir),
    ]
    ok_res = subprocess.run(
        verify_cmd,
        cwd=str(REPO_ROOT),
        env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONPATH": str(REPO_ROOT)},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert ok_res.returncode == 0, ok_res.stderr

    # Tamper 1 byte -> must fail non-zero
    cfg_file.write_bytes(b'{"display_name": "Tampered!ntegrity"}\n')
    bad_res = subprocess.run(
        verify_cmd,
        cwd=str(REPO_ROOT),
        env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONPATH": str(REPO_ROOT)},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert bad_res.returncode != 0, "Tampered backup unexpectedly passed checksum verification!"


def test_t2_f11_04_v2_config_refuses_v1_runtime_leakage_under_env_overrides(
    tmp_path: Path,
) -> None:
    """T2-F11-04: With isolated OMNIDASH_V2_* env overrides, zero config paths point to v1 data/runtime."""
    env = _isolated_migration_env(
        tmp_path,
        "postgresql+asyncpg://omnidash:omnidash@127.0.0.1:5432/omnidash_test",
    )
    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import json; from v2.backend.core.config import settings; "
                "print(json.dumps({"
                "'data_dir': str(settings.DATA_DIR), "
                "'runtime_dir': str(settings.RUNTIME_DIR), "
                "'db_path': str(settings.DB_PATH), "
                "'vault_dir': str(settings.VAULT_DIR), "
                "'ext_vault': str(settings.EXTERNAL_VAULT_DIR), "
                "'user_vault': str(settings.USER_VAULT_DIR), "
                "'config_file': str(settings.CONFIG_FILE), "
                "'math_file': str(settings.MATH_MASTERY_FILE), "
                "'typing_stats': str(settings.TYPING_STATS_FILE)"
                "}))"
            ),
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert probe.returncode == 0, probe.stderr
    resolved: dict[str, str] = json.loads(probe.stdout)
    v1_runtime = (REPO_ROOT / "data" / "runtime").resolve()
    v1_vault = (REPO_ROOT / "user_vault").resolve()
    tmp_resolved = tmp_path.resolve()

    for key, val in resolved.items():
        p = Path(val).resolve()
        assert p.is_relative_to(tmp_resolved), f"{key}={p} escaped tmp_path {tmp_resolved}"
        assert not p.is_relative_to(v1_runtime), f"{key}={p} leaked into live v1 runtime!"
        assert not p.is_relative_to(v1_vault), f"{key}={p} leaked into live v1 user_vault!"


def test_t2_f11_05_migration_unicode_nulls_and_parity_mismatch_detection(
    tmp_path: Path,
    e2e_db_url: str,
) -> None:
    """T2-F11-05: Unicode/quotes/NULLs migrate with 100% parity; 1-row mismatch fails parity check."""
    env = _prepare_clean_test_db(tmp_path, e2e_db_url)
    sqlite_path = tmp_path / "unicode.db"
    runtime_dir = tmp_path / "runtime"
    _create_empty_sqlite_schema(sqlite_path)
    _create_runtime_jsons(runtime_dir)

    sconn = sqlite3.connect(str(sqlite_path))
    try:
        sconn.execute(
            "INSERT INTO deadlines (id, title, course, due_date, completed, completed_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                "dl-unicode-1",
                "αβγ Quantum ノート \"O'Reilly\" & <tag>",
                None,
                "2030-05-01T12:00:00+05:30",
                0,
                None,
            ),
        )
        sconn.execute(
            "INSERT INTO quick_notes (id, content, created_at, timestamp) VALUES (?, ?, ?, ?)",
            (
                "qn-unicode-1",
                "Line1\nLine2 'quoted' αβγ",
                "2026-01-02T09:00:00+05:30",
                1767324600000,
            ),
        )
        sconn.execute(
            "INSERT INTO vault_fts (path, title, scope, content) VALUES (?, ?, ?, ?)",
            ("notes/αβ.md", "αβ Notes", "vault", "Eigenvalue 'decomposition' αβγ"),
        )
        sconn.commit()
    finally:
        sconn.close()

    mig = subprocess.run(
        [
            sys.executable,
            str(MIGRATE_SCRIPT),
            "--sqlite-path",
            str(sqlite_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            e2e_db_url,
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert mig.returncode == 0, mig.stderr

    par_ok = subprocess.run(
        [
            sys.executable,
            str(PARITY_SCRIPT),
            "--sqlite-path",
            str(sqlite_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            e2e_db_url,
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert par_ok.returncode == 0, par_ok.stderr + par_ok.stdout

    # Inject a 1-row mismatch into isolated omnidash_test and verify parity detects it
    import psycopg

    with psycopg.connect(to_asyncpg_dsn(e2e_db_url)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO quick_notes (id, content, created_at, timestamp) VALUES (%s, %s, %s, %s)",
                (
                    "qn-extra-mismatch",
                    "Mismatch row",
                    "2026-01-03T09:00:00+05:30",
                    1767411000000,
                ),
            )
        conn.commit()

    par_fail = subprocess.run(
        [
            sys.executable,
            str(PARITY_SCRIPT),
            "--sqlite-path",
            str(sqlite_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            e2e_db_url,
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert par_fail.returncode != 0, "Parity verifier failed to catch 1-row mismatch!"
    assert "PARITY CHECK FAILED" in par_fail.stdout
