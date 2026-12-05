"""
Isolated unit & integration tests for OmniDash v2 crypto, PostgreSQL 16 schema,
Alembic migrations, idempotent SQLite+JSON -> PostgreSQL ETL, and parity verifier.

All database operations run strictly against `OMNIDASH_TEST_DATABASE_URL`
(`omnidash_test`) and `tmp_path` fixtures — never `omnidash_v2` or live v1.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

from cryptography.fernet import Fernet
from dotenv import dotenv_values
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from v2.backend.core.crypto import (
    SECRET_PREFIX,
    decrypt_secret,
    encrypt_secret,
    generate_fernet_key,
    is_encrypted_secret,
)
from v2.backend.db import (
    Base,
    PendingVaultOp,
    TimetableEvent,
    VaultSearchDoc,
    async_dispose_engines,
    dispose_engines,
    get_async_engine,
    get_sync_engine,
    resolve_database_url,
    run_sync_db,
)
from v2.scripts.migrate_to_postgres import migrate_all
from v2.scripts.verify_migration_parity import verify_parity

ENV_FILE = PROJECT_ROOT / "v2" / ".env"


def _get_isolated_test_db_url() -> str:
    url = os.environ.get("OMNIDASH_TEST_DATABASE_URL", "").strip()
    if not url and ENV_FILE.is_file():
        url = (dotenv_values(ENV_FILE).get("OMNIDASH_TEST_DATABASE_URL") or "").strip()
    assert url, "OMNIDASH_TEST_DATABASE_URL must be configured"
    assert "omnidash_test" in url, f"Refusing to run tests on non-test DB: {url}"
    assert "omnidash_v2" not in url, "Test URL must never point to omnidash_v2"
    return url


@pytest.fixture
def isolated_test_db(monkeypatch):
    """Bind OMNIDASH_V2_DATABASE_URL to omnidash_test and ensure clean schema."""
    test_url = _get_isolated_test_db_url()
    monkeypatch.setenv("OMNIDASH_V2_DATABASE_URL", test_url)

    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(PROJECT_ROOT / "v2" / "alembic.ini"), "upgrade", "head"],
        cwd=str(PROJECT_ROOT),
        check=True,
        capture_output=True,
        text=True,
    )

    table_names = [tbl.name for tbl in reversed(Base.metadata.sorted_tables)]
    engine = get_sync_engine(test_url)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE TABLE {', '.join(table_names)} RESTART IDENTITY CASCADE"))

    yield test_url

    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE TABLE {', '.join(table_names)} RESTART IDENTITY CASCADE"))
    dispose_engines()


def _create_synthetic_sqlite(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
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
            status TEXT NOT NULL DEFAULT 'attended',
            notes TEXT DEFAULT '',
            timestamp INTEGER NOT NULL,
            UNIQUE(course_code, date, slot_id)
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
            status TEXT NOT NULL DEFAULT 'pending',
            retry_count INTEGER NOT NULL DEFAULT 0,
            last_error TEXT
        );
        CREATE VIRTUAL TABLE vault_fts USING fts5(
            path UNINDEXED,
            title,
            scope,
            content,
            tokenize='porter unicode61'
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
        ("ts-1", "Deep Study", 2700000, 1790595341427),
    )
    conn.execute(
        "INSERT INTO deadlines VALUES (?, ?, ?, ?, ?, ?)",
        ("dl-1", "Probabilistic Homework", "MSO-103", "2026-12-01T23:59:00Z", 0, None),
    )
    conn.execute(
        "INSERT INTO courses VALUES (?, ?, ?, ?, ?)",
        ("MSO-103", "Probability", "https://example.edu/mso103", 10, 1),
    )
    conn.execute(
        "INSERT INTO course_attendance VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("att-1", "MSO-103", "2026-11-25", "slot-0", "attended", "on time", 1792081873),
    )
    conn.execute(
        "INSERT INTO ritual_history VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("2026-11-26", 1, 1, 0, 1, 0, "2026-11-26T08:00:00+05:30"),
    )
    conn.execute(
        "INSERT INTO system_config VALUES (?, ?)",
        (
            "email_imap_config",
            json.dumps(
                {
                    "email": "student@example.edu",
                    "app_password": "synthetic-imap-secret",
                    "server": "imap.example.edu",
                    "port": 993,
                    "enabled": True,
                }
            ),
        ),
    )
    conn.execute(
        "INSERT INTO inbox_items VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "ib-1",
            "<msg-1@example.edu>",
            "Quiz Friday",
            "prof@example.edu",
            "Remember quiz",
            "2026-11-28",
            "MSO-103",
            "pending",
            "2026-11-26T07:00:00Z",
            "2026-11-26T07:00:00Z",
            "Full text",
            "academic",
            "high",
            "<p>Full text</p>",
            json.dumps([{"filename": "syllabus.pdf", "size": 1024}]),
        ),
    )
    conn.execute(
        "INSERT INTO inbox_tokens VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("tok-1", "access-abc", "refresh-xyz", "2026-12-01T00:00:00Z", "imap", "2026-11-26T00:00:00Z", "2026-11-26T00:00:00Z"),
    )
    conn.execute(
        "INSERT INTO mastered_puzzles VALUES (?, ?, ?, ?)",
        ("puz-1", "Expected Coin Flips", "2026-11-26T05:00:00Z", 1792081873),
    )
    conn.execute(
        "INSERT INTO daily_quotes_history VALUES (?, ?, ?, ?, ?)",
        ("2026-11-26", "Stay sharp.", "Anonymous", "curated", 1792081873),
    )
    conn.execute(
        "INSERT INTO quick_notes VALUES (?, ?, ?, ?)",
        ("qn-1", "Review Markov chains", "2026-11-26T06:00:00Z", 1792081873),
    )
    conn.execute(
        "INSERT INTO pending_vault_ops (id, operation, rel_path, content, target_rel_path, created_at, status, retry_count, last_error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (7, "write", "notes/markov.md", b"# Markov Chains\nErgodic theorem", None, "2026-11-26T07:30:00Z", "pending", 1, None),
    )
    conn.execute(
        "INSERT INTO vault_fts (path, title, scope, content) VALUES (?, ?, ?, ?)",
        ("notes/markov.md", "Markov Chains", "vault", "Stationary distributions and ergodic theorem."),
    )
    conn.execute(
        "INSERT INTO vault_fts (path, title, scope, content) VALUES (?, ?, ?, ?)",
        ("/arena#puzzle-puz-1", "Expected Coin Flips", "puzzles", "How many flips until two consecutive heads?"),
    )
    conn.execute(
        "INSERT INTO vault_fts_meta VALUES (?, ?, ?)",
        ("notes/markov.md", 1792081800.25, 1792081850.5),
    )
    conn.execute(
        "INSERT INTO vault_fts_meta VALUES (?, ?, ?)",
        ("__puzzles_file__", 1792081700.0, 1792081850.5),
    )
    conn.commit()
    conn.close()


def _create_synthetic_runtime(runtime_dir: Path) -> None:
    runtime_dir.mkdir(parents=True, exist_ok=True)
    (runtime_dir / "typing").mkdir(parents=True, exist_ok=True)
    (runtime_dir / "math_mastery.json").write_text(
        json.dumps({"version": 1, "activeMode": "easy", "modes": {"easy": {"lap": 2, "mastered": {"2+3": {"date": 1790595341427, "time": 1.1}}}}}),
        encoding="utf-8",
    )
    (runtime_dir / "typing" / "stats.json").write_text(
        json.dumps({"bestWpm": 112, "runs": 14, "snippetPbs": {"s1": 112}}),
        encoding="utf-8",
    )
    (runtime_dir / "config.json").write_text(
        json.dumps({"cf_handle": "tourist_test", "display_name": "Test User"}),
        encoding="utf-8",
    )
    # Superseded legacy JSONs that must NOT be migrated over SQLite
    (runtime_dir / "deadlines.json").write_text(
        json.dumps([{"id": "stale-deleted-dl", "title": "Should Not Resurrect"}]),
        encoding="utf-8",
    )
    (runtime_dir / "courses.json").write_text(json.dumps({}), encoding="utf-8")
    (runtime_dir / "timer_sessions.json").write_text(json.dumps([]), encoding="utf-8")


def test_crypto_roundtrip_and_idempotency(monkeypatch):
    key = generate_fernet_key()
    monkeypatch.setenv("OMNIDASH_V2_FERNET_KEY", key)

    secret = "my-super-secret-imap-pass"
    enc1 = encrypt_secret(secret)
    assert enc1.startswith(SECRET_PREFIX)
    assert is_encrypted_secret(enc1)
    assert secret not in enc1

    # Idempotent: does not double-encrypt
    enc2 = encrypt_secret(enc1)
    assert enc2 == enc1
    assert decrypt_secret(enc2) == secret

    # Empty, None, legacy plaintext, and invalid types
    assert encrypt_secret("") == ""
    assert encrypt_secret(None) == ""
    assert decrypt_secret("") == ""
    assert decrypt_secret(None) == ""
    assert decrypt_secret("legacy-plaintext-password") == "legacy-plaintext-password"
    assert not is_encrypted_secret(SECRET_PREFIX)
    assert not is_encrypted_secret("plain")

    with pytest.raises(TypeError):
        encrypt_secret(12345)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        decrypt_secret(12345)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        encrypt_secret(SECRET_PREFIX)
    with pytest.raises(ValueError):
        decrypt_secret(SECRET_PREFIX)


def test_crypto_tampered_and_missing_key(monkeypatch, tmp_path):
    key = generate_fernet_key()
    monkeypatch.setenv("OMNIDASH_V2_FERNET_KEY", key)
    enc = encrypt_secret("confidential-token-999")

    # Tampered token must fail without leaking key/secret
    tampered = enc[:-4] + ("AAAA" if not enc.endswith("AAAA") else "BBBB")
    with pytest.raises(ValueError) as exc_info:
        decrypt_secret(tampered)
    assert key not in str(exc_info.value)
    assert "confidential-token-999" not in str(exc_info.value)

    # Wrong key must fail
    monkeypatch.setenv("OMNIDASH_V2_FERNET_KEY", generate_fernet_key())
    with pytest.raises(ValueError):
        decrypt_secret(enc)

    # Empty env var must fail and NOT fall back to v2/.env
    monkeypatch.setenv("OMNIDASH_V2_FERNET_KEY", "")
    with pytest.raises(ValueError, match="not configured"):
        encrypt_secret("abc")

    # Invalid key must fail without echoing key
    bad_key = "not-a-valid-fernet-key"
    monkeypatch.setenv("OMNIDASH_V2_FERNET_KEY", bad_key)
    with pytest.raises(ValueError) as bad_exc:
        encrypt_secret("abc")
    assert bad_key not in str(bad_exc.value)

    # Custom OMNIDASH_V2_ENV_FILE fallback when env var is unset
    monkeypatch.delenv("OMNIDASH_V2_FERNET_KEY", raising=False)
    custom_env = tmp_path / "custom.env"
    custom_key = Fernet.generate_key().decode("ascii")
    custom_env.write_text(f"OMNIDASH_V2_FERNET_KEY={custom_key}\n", encoding="utf-8")
    monkeypatch.setenv("OMNIDASH_V2_ENV_FILE", str(custom_env))
    cipher = encrypt_secret("env-file-secret")
    assert decrypt_secret(cipher) == "env-file-secret"


@pytest.mark.asyncio
async def test_dynamic_database_url_switching(isolated_test_db, monkeypatch):
    assert resolve_database_url(sync=False).startswith("postgresql+asyncpg://")
    assert resolve_database_url(sync=True).startswith("postgresql+psycopg://")
    assert "omnidash_test" in resolve_database_url()

    ae = get_async_engine()
    async with ae.connect() as conn:
        val = (await conn.execute(text("SELECT current_database()"))).scalar_one()
        assert val == "omnidash_test"

    se = get_sync_engine()
    with se.connect() as conn:
        val = conn.execute(text("SELECT current_database()")).scalar_one()
        assert val == "omnidash_test"

    monkeypatch.setenv("OMNIDASH_V2_DATABASE_URL", "")
    with pytest.raises(ValueError):
        resolve_database_url()

    await async_dispose_engines()


def test_alembic_schema_tables_gin_and_tsvector(isolated_test_db):
    engine = get_sync_engine(isolated_test_db)
    with engine.connect() as conn:
        tables = {
            row[0]
            for row in conn.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            ).all()
        }
        expected = {tbl.name for tbl in Base.metadata.sorted_tables} | {"alembic_version"}
        assert expected.issubset(tables)

        gin_rows = conn.execute(
            text(
                "SELECT indexname, indexdef FROM pg_indexes "
                "WHERE tablename = 'vault_search_docs' AND indexname = 'idx_vault_search_docs_tsv'"
            )
        ).all()
        assert len(gin_rows) == 1
        assert "using gin" in gin_rows[0][1].lower()

    # Verify TSVECTOR Computed column + full-text query
    with run_sync_db(isolated_test_db) as session:
        session.add(
            VaultSearchDoc(
                path="notes/stochastic.md",
                title="Stochastic Calculus",
                scope="vault",
                content="Ito lemma and Brownian motion martingale analysis.",
            )
        )

    with engine.connect() as conn:
        hits = conn.execute(
            text(
                "SELECT path FROM vault_search_docs "
                "WHERE search_vector @@ plainto_tsquery('english', 'Brownian martingale')"
            )
        ).all()
        assert [r[0] for r in hits] == ["notes/stochastic.md"]

    # Verify timetable_events check constraint
    with pytest.raises(IntegrityError):
        with run_sync_db(isolated_test_db) as session:
            session.add(
                TimetableEvent(
                    id="bad-ev",
                    title="Invalid Slot",
                    day_of_week=0,
                    start_minutes=600,
                    end_minutes=550,
                )
            )


def test_migration_dry_run_idempotency_sequence_and_parity(
    isolated_test_db, monkeypatch, tmp_path
):
    monkeypatch.setenv("OMNIDASH_V2_FERNET_KEY", generate_fernet_key())
    sqlite_path = tmp_path / "synthetic.db"
    runtime_dir = tmp_path / "runtime"
    _create_synthetic_sqlite(sqlite_path)
    _create_synthetic_runtime(runtime_dir)

    # 1. Dry-run commits 0 rows
    dry_counts = migrate_all(
        sqlite_path=sqlite_path,
        runtime_dir=runtime_dir,
        database_url=isolated_test_db,
        dry_run=True,
    )
    assert dry_counts["inbox_items"] == 1
    engine = get_sync_engine(isolated_test_db)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM inbox_items")).scalar_one() == 0
        assert conn.execute(text("SELECT COUNT(*) FROM app_state_kv")).scalar_one() == 0

    # 2. First real migration
    migrate_all(
        sqlite_path=sqlite_path,
        runtime_dir=runtime_dir,
        database_url=isolated_test_db,
        dry_run=False,
    )
    with engine.connect() as conn:
        imap_cfg_1 = conn.execute(
            text("SELECT value FROM system_config WHERE key = 'email_imap_config'")
        ).scalar_one()
        assert is_encrypted_secret(imap_cfg_1["app_password"])
        assert decrypt_secret(imap_cfg_1["app_password"]) == "synthetic-imap-secret"
        # Superseded deadlines.json row must not be present
        dl_ids = {
            r[0] for r in conn.execute(text("SELECT id FROM deadlines")).all()
        }
        assert dl_ids == {"dl-1"}

    # 3. Second real migration (idempotent: 0 duplicates, ciphertext preserved)
    migrate_all(
        sqlite_path=sqlite_path,
        runtime_dir=runtime_dir,
        database_url=isolated_test_db,
        dry_run=False,
    )
    with engine.connect() as conn:
        imap_cfg_2 = conn.execute(
            text("SELECT value FROM system_config WHERE key = 'email_imap_config'")
        ).scalar_one()
        assert imap_cfg_2["app_password"] == imap_cfg_1["app_password"]
        assert conn.execute(text("SELECT COUNT(*) FROM vault_search_docs")).scalar_one() == 2

    # 4. Parity verifier CLI exits 0
    res = subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "v2" / "scripts" / "verify_migration_parity.py"),
            "--sqlite-path",
            str(sqlite_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            isolated_test_db,
        ],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert "PARITY CHECK PASSED" in res.stdout
    assert "synthetic-imap-secret" not in res.stdout

    # 5. pending_vault_ops identity sequence reset allows subsequent inserts after explicit id=7
    with run_sync_db(isolated_test_db) as session:
        new_op = PendingVaultOp(
            operation="write",
            rel_path="notes/after_migration.md",
            content=b"ok",
            created_at="2026-11-26T09:00:00Z",
        )
        session.add(new_op)
        session.flush()
        assert new_op.id >= 8


def test_parity_verifier_detects_tamper(isolated_test_db, monkeypatch, tmp_path):
    monkeypatch.setenv("OMNIDASH_V2_FERNET_KEY", generate_fernet_key())
    sqlite_path = tmp_path / "synthetic.db"
    runtime_dir = tmp_path / "runtime"
    _create_synthetic_sqlite(sqlite_path)
    _create_synthetic_runtime(runtime_dir)

    migrate_all(
        sqlite_path=sqlite_path,
        runtime_dir=runtime_dir,
        database_url=isolated_test_db,
        dry_run=False,
    )

    # Tamper a migrated row in omnidash_test
    engine = get_sync_engine(isolated_test_db)
    with engine.begin() as conn:
        conn.execute(text("UPDATE deadlines SET title = 'Tampered Title' WHERE id = 'dl-1'"))

    passed, _, mismatches = verify_parity(
        sqlite_path=sqlite_path,
        runtime_dir=runtime_dir,
        database_url=isolated_test_db,
    )
    assert not passed
    assert any("deadlines[dl-1].title" in m for m in mismatches)

    res = subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "v2" / "scripts" / "verify_migration_parity.py"),
            "--sqlite-path",
            str(sqlite_path),
            "--runtime-dir",
            str(runtime_dir),
            "--database-url",
            isolated_test_db,
        ],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
    )
    assert res.returncode != 0
    assert "PARITY CHECK FAILED" in res.stdout
    assert "synthetic-imap-secret" not in res.stdout + res.stderr
