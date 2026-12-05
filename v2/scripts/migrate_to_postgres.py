#!/usr/bin/env python3
"""
Idempotent SQLite + Runtime JSON -> PostgreSQL 16 Migration Script for OmniDash v2.

Reads live v1 SQLite strictly via `mode=ro` URI and active runtime JSONs
(`math_mastery.json`, `typing/stats.json`, `config.json`) without mutating
v1 files or printing secrets. Safe to re-run repeatedly with zero duplicates.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from v2.backend.core.crypto import decrypt_secret, encrypt_secret, is_encrypted_secret  # noqa: E402
from v2.backend.db.engine import dispose_engines, get_sync_engine  # noqa: E402
from v2.backend.db.models import (  # noqa: E402
    AppStateKV,
    Course,
    CourseAttendance,
    DailyQuoteHistory,
    Deadline,
    InboxItem,
    InboxToken,
    MasteredPuzzle,
    PendingVaultOp,
    QuickNote,
    RitualHistory,
    SystemConfig,
    TimerSession,
    VaultFtsMeta,
    VaultSearchDoc,
)

DEFAULT_SQLITE_PATH = PROJECT_ROOT / "data" / "runtime" / "omnidash.db"
DEFAULT_RUNTIME_DIR = PROJECT_ROOT / "data" / "runtime"

ACTIVE_JSON_MAP = (
    ("math_mastery", Path("math_mastery.json")),
    ("typing_stats", Path("typing/stats.json")),
    ("app_config", Path("config.json")),
)


def _open_sqlite_ro(sqlite_path: Path) -> sqlite3.Connection:
    resolved = sqlite_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"SQLite database not found: {resolved}")
    uri = f"file:{resolved}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=30.0)
    conn.row_factory = sqlite3.Row
    return conn


def _parse_json_value(raw: Any, default: Any = None) -> Any:
    if raw is None:
        return default
    if isinstance(raw, (dict, list, int, float, bool)):
        return raw
    if isinstance(raw, str):
        stripped = raw.strip()
        if not stripped:
            return default
        return json.loads(stripped)
    return default


def _reset_identity_sequence(pg_conn: Connection, table_name: str, column_name: str = "id") -> None:
    pg_conn.execute(
        text(
            f"SELECT setval("
            f"pg_get_serial_sequence(:tbl, :col), "
            f"COALESCE((SELECT MAX({column_name}) FROM {table_name}), 0) + 1, "
            f"false)"
        ),
        {"tbl": table_name, "col": column_name},
    )


def _protect_system_config_value(
    pg_conn: Connection, key: str, value: Any
) -> Any:
    if key != "email_imap_config" or not isinstance(value, dict):
        return value

    updated = dict(value)
    raw_pw = updated.get("app_password")
    if isinstance(raw_pw, str) and raw_pw:
        plain_pw = decrypt_secret(raw_pw) if is_encrypted_secret(raw_pw) else raw_pw
        existing_row = pg_conn.execute(
            select(SystemConfig.value).where(SystemConfig.key == key)
        ).scalar_one_or_none()
        if isinstance(existing_row, dict):
            existing_pw = existing_row.get("app_password")
            if is_encrypted_secret(existing_pw):
                try:
                    if decrypt_secret(existing_pw) == plain_pw:
                        updated["app_password"] = existing_pw
                        return updated
                except ValueError:
                    pass
        updated["app_password"] = encrypt_secret(plain_pw)
    return updated


def migrate_all(
    sqlite_path: Path,
    runtime_dir: Path,
    database_url: Optional[str] = None,
    dry_run: bool = False,
) -> Dict[str, int]:
    """Run idempotent ETL from SQLite (ro) and active JSONs into PostgreSQL."""
    if not runtime_dir.is_dir():
        raise FileNotFoundError(f"Runtime directory not found: {runtime_dir}")

    counts: Dict[str, int] = {}
    sconn = _open_sqlite_ro(sqlite_path)
    engine = get_sync_engine(database_url=database_url)

    try:
        sqlite_tables = {
            row[0]
            for row in sconn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }

        with engine.connect() as pg_conn:
            trans = pg_conn.begin()
            try:
                # 1. timer_sessions
                rows = [
                    {
                        "id": r["id"],
                        "label": r["label"],
                        "duration_ms": int(r["duration_ms"]),
                        "timestamp": int(r["timestamp"]),
                    }
                    for r in sconn.execute(
                        "SELECT id, label, duration_ms, timestamp FROM timer_sessions"
                    ).fetchall()
                ] if "timer_sessions" in sqlite_tables else []
                if rows:
                    stmt = pg_insert(TimerSession).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["id"],
                        set_={
                            "label": stmt.excluded.label,
                            "duration_ms": stmt.excluded.duration_ms,
                            "timestamp": stmt.excluded.timestamp,
                        },
                    )
                    pg_conn.execute(stmt)
                counts["timer_sessions"] = len(rows)

                # 2. deadlines
                rows = [
                    {
                        "id": r["id"],
                        "title": r["title"],
                        "course": r["course"],
                        "due_date": r["due_date"],
                        "completed": bool(r["completed"]),
                        "completed_at": r["completed_at"],
                    }
                    for r in sconn.execute(
                        "SELECT id, title, course, due_date, completed, completed_at FROM deadlines"
                    ).fetchall()
                ] if "deadlines" in sqlite_tables else []
                if rows:
                    stmt = pg_insert(Deadline).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["id"],
                        set_={
                            "title": stmt.excluded.title,
                            "course": stmt.excluded.course,
                            "due_date": stmt.excluded.due_date,
                            "completed": stmt.excluded.completed,
                            "completed_at": stmt.excluded.completed_at,
                        },
                    )
                    pg_conn.execute(stmt)
                counts["deadlines"] = len(rows)

                # 3. courses
                rows = [
                    {
                        "code": r["code"],
                        "name": r["name"],
                        "url": r["url"],
                        "base_attended": int(r["base_attended"] or 0),
                        "base_missed": int(r["base_missed"] or 0),
                    }
                    for r in sconn.execute(
                        "SELECT code, name, url, base_attended, base_missed FROM courses"
                    ).fetchall()
                ] if "courses" in sqlite_tables else []
                if rows:
                    stmt = pg_insert(Course).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["code"],
                        set_={
                            "name": stmt.excluded.name,
                            "url": stmt.excluded.url,
                            "base_attended": stmt.excluded.base_attended,
                            "base_missed": stmt.excluded.base_missed,
                        },
                    )
                    pg_conn.execute(stmt)
                counts["courses"] = len(rows)

                # 4. course_attendance
                rows = [
                    {
                        "id": r["id"],
                        "course_code": r["course_code"],
                        "date": r["date"],
                        "slot_id": r["slot_id"],
                        "status": r["status"] or "attended",
                        "notes": r["notes"] if r["notes"] is not None else "",
                        "timestamp": int(r["timestamp"]),
                    }
                    for r in sconn.execute(
                        "SELECT id, course_code, date, slot_id, status, notes, timestamp FROM course_attendance"
                    ).fetchall()
                ] if "course_attendance" in sqlite_tables else []
                if rows:
                    stmt = pg_insert(CourseAttendance).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["id"],
                        set_={
                            "course_code": stmt.excluded.course_code,
                            "date": stmt.excluded.date,
                            "slot_id": stmt.excluded.slot_id,
                            "status": stmt.excluded.status,
                            "notes": stmt.excluded.notes,
                            "timestamp": stmt.excluded.timestamp,
                        },
                    )
                    pg_conn.execute(stmt)
                counts["course_attendance"] = len(rows)

                # 5. ritual_history
                rows = [
                    {
                        "date": r["date"],
                        "math": bool(r["math"]),
                        "prob": bool(r["prob"]),
                        "cp": bool(r["cp"]),
                        "course": bool(r["course"]),
                        "completed": bool(r["completed"]),
                        "updated_at": r["updated_at"],
                    }
                    for r in sconn.execute(
                        "SELECT date, math, prob, cp, course, completed, updated_at FROM ritual_history"
                    ).fetchall()
                ] if "ritual_history" in sqlite_tables else []
                if rows:
                    stmt = pg_insert(RitualHistory).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["date"],
                        set_={
                            "math": stmt.excluded.math,
                            "prob": stmt.excluded.prob,
                            "cp": stmt.excluded.cp,
                            "course": stmt.excluded.course,
                            "completed": stmt.excluded.completed,
                            "updated_at": stmt.excluded.updated_at,
                        },
                    )
                    pg_conn.execute(stmt)
                counts["ritual_history"] = len(rows)

                # 6. system_config (encrypts email_imap_config.app_password once)
                rows = []
                if "system_config" in sqlite_tables:
                    for r in sconn.execute("SELECT key, value FROM system_config").fetchall():
                        parsed = _parse_json_value(r["value"], default=None)
                        protected = _protect_system_config_value(pg_conn, r["key"], parsed)
                        rows.append({"key": r["key"], "value": protected})
                if rows:
                    stmt = pg_insert(SystemConfig).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["key"],
                        set_={
                            "value": stmt.excluded.value,
                            "updated_at": func.now(),
                        },
                    )
                    pg_conn.execute(stmt)
                counts["system_config"] = len(rows)

                # 7. inbox_items
                rows = [
                    {
                        "id": r["id"],
                        "msg_id": r["msg_id"],
                        "subject": r["subject"],
                        "sender": r["sender"],
                        "snippet": r["snippet"],
                        "guessed_date": r["guessed_date"],
                        "course": r["course"],
                        "status": r["status"] or "pending",
                        "created_at": r["created_at"],
                        "updated_at": r["updated_at"],
                        "body": r["body"],
                        "category": r["category"] or "academic",
                        "confidence": r["confidence"] or "medium",
                        "html_body": r["html_body"],
                        "attachments": _parse_json_value(r["attachments"], default=[]),
                    }
                    for r in sconn.execute(
                        "SELECT id, msg_id, subject, sender, snippet, guessed_date, course, "
                        "status, created_at, updated_at, body, category, confidence, html_body, attachments "
                        "FROM inbox_items"
                    ).fetchall()
                ] if "inbox_items" in sqlite_tables else []
                if rows:
                    stmt = pg_insert(InboxItem).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["id"],
                        set_={
                            "msg_id": stmt.excluded.msg_id,
                            "subject": stmt.excluded.subject,
                            "sender": stmt.excluded.sender,
                            "snippet": stmt.excluded.snippet,
                            "guessed_date": stmt.excluded.guessed_date,
                            "course": stmt.excluded.course,
                            "status": stmt.excluded.status,
                            "created_at": stmt.excluded.created_at,
                            "updated_at": stmt.excluded.updated_at,
                            "body": stmt.excluded.body,
                            "category": stmt.excluded.category,
                            "confidence": stmt.excluded.confidence,
                            "html_body": stmt.excluded.html_body,
                            "attachments": stmt.excluded.attachments,
                        },
                    )
                    pg_conn.execute(stmt)
                counts["inbox_items"] = len(rows)

                # 8. inbox_tokens
                rows = [
                    {
                        "id": r["id"],
                        "access_token": r["access_token"],
                        "refresh_token": r["refresh_token"],
                        "token_expiry": r["token_expiry"],
                        "scopes": r["scopes"],
                        "created_at": r["created_at"],
                        "updated_at": r["updated_at"],
                    }
                    for r in sconn.execute(
                        "SELECT id, access_token, refresh_token, token_expiry, scopes, created_at, updated_at "
                        "FROM inbox_tokens"
                    ).fetchall()
                ] if "inbox_tokens" in sqlite_tables else []
                if rows:
                    stmt = pg_insert(InboxToken).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["id"],
                        set_={
                            "access_token": stmt.excluded.access_token,
                            "refresh_token": stmt.excluded.refresh_token,
                            "token_expiry": stmt.excluded.token_expiry,
                            "scopes": stmt.excluded.scopes,
                            "created_at": stmt.excluded.created_at,
                            "updated_at": stmt.excluded.updated_at,
                        },
                    )
                    pg_conn.execute(stmt)
                counts["inbox_tokens"] = len(rows)

                # 9. mastered_puzzles
                rows = [
                    {
                        "puzzle_id": r["puzzle_id"],
                        "title": r["title"] or "",
                        "mastered_at": r["mastered_at"],
                        "timestamp": int(r["timestamp"]),
                    }
                    for r in sconn.execute(
                        "SELECT puzzle_id, title, mastered_at, timestamp FROM mastered_puzzles"
                    ).fetchall()
                ] if "mastered_puzzles" in sqlite_tables else []
                if rows:
                    stmt = pg_insert(MasteredPuzzle).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["puzzle_id"],
                        set_={
                            "title": stmt.excluded.title,
                            "mastered_at": stmt.excluded.mastered_at,
                            "timestamp": stmt.excluded.timestamp,
                        },
                    )
                    pg_conn.execute(stmt)
                counts["mastered_puzzles"] = len(rows)

                # 10. daily_quotes_history
                rows = [
                    {
                        "date": r["date"],
                        "text": r["text"],
                        "author": r["author"],
                        "source": r["source"],
                        "timestamp": int(r["timestamp"]),
                    }
                    for r in sconn.execute(
                        "SELECT date, text, author, source, timestamp FROM daily_quotes_history"
                    ).fetchall()
                ] if "daily_quotes_history" in sqlite_tables else []
                if rows:
                    stmt = pg_insert(DailyQuoteHistory).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["date"],
                        set_={
                            "text": stmt.excluded.text,
                            "author": stmt.excluded.author,
                            "source": stmt.excluded.source,
                            "timestamp": stmt.excluded.timestamp,
                        },
                    )
                    pg_conn.execute(stmt)
                counts["daily_quotes_history"] = len(rows)

                # 11. quick_notes
                rows = [
                    {
                        "id": r["id"],
                        "content": r["content"],
                        "created_at": r["created_at"],
                        "timestamp": int(r["timestamp"]),
                    }
                    for r in sconn.execute(
                        "SELECT id, content, created_at, timestamp FROM quick_notes"
                    ).fetchall()
                ] if "quick_notes" in sqlite_tables else []
                if rows:
                    stmt = pg_insert(QuickNote).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["id"],
                        set_={
                            "content": stmt.excluded.content,
                            "created_at": stmt.excluded.created_at,
                            "timestamp": stmt.excluded.timestamp,
                        },
                    )
                    pg_conn.execute(stmt)
                counts["quick_notes"] = len(rows)

                # 12. pending_vault_ops
                rows = [
                    {
                        "id": int(r["id"]),
                        "operation": r["operation"],
                        "rel_path": r["rel_path"],
                        "content": bytes(r["content"]) if r["content"] is not None else None,
                        "target_rel_path": r["target_rel_path"],
                        "created_at": r["created_at"],
                        "status": r["status"] or "pending",
                        "retry_count": int(r["retry_count"] or 0),
                        "last_error": r["last_error"],
                    }
                    for r in sconn.execute(
                        "SELECT id, operation, rel_path, content, target_rel_path, "
                        "created_at, status, retry_count, last_error FROM pending_vault_ops"
                    ).fetchall()
                ] if "pending_vault_ops" in sqlite_tables else []
                if rows:
                    stmt = pg_insert(PendingVaultOp).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["id"],
                        set_={
                            "operation": stmt.excluded.operation,
                            "rel_path": stmt.excluded.rel_path,
                            "content": stmt.excluded.content,
                            "target_rel_path": stmt.excluded.target_rel_path,
                            "created_at": stmt.excluded.created_at,
                            "status": stmt.excluded.status,
                            "retry_count": stmt.excluded.retry_count,
                            "last_error": stmt.excluded.last_error,
                        },
                    )
                    pg_conn.execute(stmt)
                _reset_identity_sequence(pg_conn, "pending_vault_ops", "id")
                counts["pending_vault_ops"] = len(rows)

                # 13 & 14. vault_fts_meta + vault_search_docs (from vault_fts)
                meta_rows = [
                    {
                        "path": r["path"],
                        "mtime": float(r["mtime"]),
                        "indexed_at": float(r["indexed_at"]),
                    }
                    for r in sconn.execute(
                        "SELECT path, mtime, indexed_at FROM vault_fts_meta"
                    ).fetchall()
                ] if "vault_fts_meta" in sqlite_tables else []
                meta_by_path = {r["path"]: r for r in meta_rows}
                if meta_rows:
                    stmt = pg_insert(VaultFtsMeta).values(meta_rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["path"],
                        set_={
                            "mtime": stmt.excluded.mtime,
                            "indexed_at": stmt.excluded.indexed_at,
                        },
                    )
                    pg_conn.execute(stmt)
                counts["vault_fts_meta"] = len(meta_rows)

                fts_rows = [
                    {
                        "path": r["path"],
                        "title": r["title"] or "",
                        "scope": r["scope"] or "vault",
                        "content": r["content"] or "",
                        "mtime": meta_by_path[r["path"]]["mtime"]
                        if r["path"] in meta_by_path
                        else None,
                        "indexed_at": meta_by_path[r["path"]]["indexed_at"]
                        if r["path"] in meta_by_path
                        else None,
                    }
                    for r in sconn.execute(
                        "SELECT path, title, scope, content FROM vault_fts"
                    ).fetchall()
                ] if "vault_fts" in sqlite_tables else []
                if fts_rows:
                    stmt = pg_insert(VaultSearchDoc).values(fts_rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["path"],
                        set_={
                            "title": stmt.excluded.title,
                            "scope": stmt.excluded.scope,
                            "content": stmt.excluded.content,
                            "mtime": stmt.excluded.mtime,
                            "indexed_at": stmt.excluded.indexed_at,
                        },
                    )
                    pg_conn.execute(stmt)
                _reset_identity_sequence(pg_conn, "vault_search_docs", "id")
                counts["vault_search_docs"] = len(fts_rows)

                # 15. Active runtime JSONs -> app_state_kv
                kv_rows: List[Dict[str, Any]] = []
                for kv_key, rel_file in ACTIVE_JSON_MAP:
                    json_path = runtime_dir / rel_file
                    if not json_path.is_file():
                        raise FileNotFoundError(
                            f"Required active runtime JSON missing: {json_path}"
                        )
                    payload = json.loads(json_path.read_text(encoding="utf-8"))
                    kv_rows.append({"key": kv_key, "value": payload})

                stmt = pg_insert(AppStateKV).values(kv_rows)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["key"],
                    set_={
                        "value": stmt.excluded.value,
                        "updated_at": func.now(),
                    },
                )
                pg_conn.execute(stmt)
                counts["app_state_kv"] = len(kv_rows)

                if dry_run:
                    trans.rollback()
                else:
                    trans.commit()
            except Exception:
                trans.rollback()
                raise
    finally:
        sconn.close()
        dispose_engines()

    return counts


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Idempotent SQLite + active runtime JSON -> PostgreSQL 16 migration."
    )
    parser.add_argument("--sqlite-path", type=Path, default=DEFAULT_SQLITE_PATH)
    parser.add_argument("--runtime-dir", type=Path, default=DEFAULT_RUNTIME_DIR)
    parser.add_argument("--database-url", type=str, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    counts = migrate_all(
        sqlite_path=args.sqlite_path,
        runtime_dir=args.runtime_dir,
        database_url=args.database_url,
        dry_run=args.dry_run,
    )
    mode_label = "DRY-RUN (rolled back)" if args.dry_run else "COMMITTED"
    print(f"Migration {mode_label}:")
    for table, count in counts.items():
        print(f"  {table}: {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
