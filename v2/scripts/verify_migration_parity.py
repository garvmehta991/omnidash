#!/usr/bin/env python3
"""
Migration Parity Verifier for OmniDash v2.

Compares row counts and field-level values between read-only v1 SQLite + active
runtime JSONs and PostgreSQL 16 (`omnidash_v2` or `--database-url`).
Decrypts `email_imap_config.app_password` in memory without ever printing secrets.
Exits 0 on full parity, 1 on any discrepancy.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sqlite3
import sys
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select, text
from sqlalchemy.engine import Connection

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from v2.backend.core.crypto import decrypt_secret, is_encrypted_secret  # noqa: E402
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
    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True, timeout=30.0)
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


def _compare_records(
    label: str,
    src_map: Dict[Any, Dict[str, Any]],
    dst_map: Dict[Any, Dict[str, Any]],
    mismatches: List[str],
    float_fields: Tuple[str, ...] = (),
) -> None:
    if len(src_map) != len(dst_map):
        mismatches.append(
            f"{label}: row count mismatch (sqlite={len(src_map)}, postgres={len(dst_map)})"
        )
    missing = set(src_map) - set(dst_map)
    extra = set(dst_map) - set(src_map)
    if missing:
        mismatches.append(f"{label}: missing keys in postgres: {sorted(missing)[:5]}")
    if extra:
        mismatches.append(f"{label}: unexpected extra keys in postgres: {sorted(extra)[:5]}")

    for pk in sorted(set(src_map) & set(dst_map)):
        srow = src_map[pk]
        drow = dst_map[pk]
        for field, sval in srow.items():
            dval = drow.get(field)
            if field in float_fields:
                if not math.isclose(float(sval), float(dval), rel_tol=1e-9, abs_tol=1e-6):
                    mismatches.append(f"{label}[{pk}].{field}: float mismatch")
            elif sval != dval:
                mismatches.append(f"{label}[{pk}].{field}: value mismatch")


def _verify_system_config(
    sconn: sqlite3.Connection,
    pg_conn: Connection,
    mismatches: List[str],
) -> Tuple[int, int]:
    srows = {
        r["key"]: _parse_json_value(r["value"], default=None)
        for r in sconn.execute("SELECT key, value FROM system_config").fetchall()
    }
    prows = {
        r.key: r.value
        for r in pg_conn.execute(select(SystemConfig.key, SystemConfig.value)).all()
    }

    if len(srows) != len(prows):
        mismatches.append(
            f"system_config: row count mismatch (sqlite={len(srows)}, postgres={len(prows)})"
        )
    if set(srows) != set(prows):
        mismatches.append("system_config: key set mismatch")
        return len(srows), len(prows)

    for key, sval in srows.items():
        pval = prows[key]
        if key == "email_imap_config" and isinstance(sval, dict) and isinstance(pval, dict):
            s_copy = dict(sval)
            p_copy = dict(pval)
            s_pw = s_copy.pop("app_password", "")
            p_pw = p_copy.pop("app_password", "")
            if s_pw:
                if not is_encrypted_secret(p_pw):
                    mismatches.append(
                        "system_config[email_imap_config].app_password: not encrypted with enc:v1:"
                    )
                else:
                    try:
                        expected_plain = (
                            decrypt_secret(s_pw) if is_encrypted_secret(s_pw) else s_pw
                        )
                        if decrypt_secret(p_pw) != expected_plain:
                            mismatches.append(
                                "system_config[email_imap_config].app_password: decrypted value mismatch"
                            )
                    except ValueError:
                        mismatches.append(
                            "system_config[email_imap_config].app_password: decryption failed"
                        )
            elif p_pw:
                mismatches.append(
                    "system_config[email_imap_config].app_password: unexpected non-empty password"
                )
            if s_copy != p_copy:
                mismatches.append("system_config[email_imap_config]: non-secret field mismatch")
        elif sval != pval:
            mismatches.append(f"system_config[{key}]: value mismatch")

    return len(srows), len(prows)


def verify_parity(
    sqlite_path: Path,
    runtime_dir: Path,
    database_url: Optional[str] = None,
) -> Tuple[bool, Dict[str, Tuple[int, int]], List[str]]:
    """Return `(passed, summary_counts, mismatch_messages)`."""
    if not runtime_dir.is_dir():
        raise FileNotFoundError(f"Runtime directory not found: {runtime_dir}")

    sconn = _open_sqlite_ro(sqlite_path)
    engine = get_sync_engine(database_url=database_url)
    summary: Dict[str, Tuple[int, int]] = {}
    mismatches: List[str] = []

    try:
        with engine.connect() as pg_conn:
            # 1. timer_sessions
            s_timer = {
                r["id"]: {
                    "label": r["label"],
                    "duration_ms": int(r["duration_ms"]),
                    "timestamp": int(r["timestamp"]),
                }
                for r in sconn.execute(
                    "SELECT id, label, duration_ms, timestamp FROM timer_sessions"
                ).fetchall()
            }
            p_timer = {
                r.id: {
                    "label": r.label,
                    "duration_ms": r.duration_ms,
                    "timestamp": r.timestamp,
                }
                for r in pg_conn.execute(
                    select(
                        TimerSession.id,
                        TimerSession.label,
                        TimerSession.duration_ms,
                        TimerSession.timestamp,
                    )
                ).all()
            }
            summary["timer_sessions"] = (len(s_timer), len(p_timer))
            _compare_records("timer_sessions", s_timer, p_timer, mismatches)

            # 2. deadlines
            s_dl = {
                r["id"]: {
                    "title": r["title"],
                    "course": r["course"],
                    "due_date": r["due_date"],
                    "completed": bool(r["completed"]),
                    "completed_at": r["completed_at"],
                }
                for r in sconn.execute(
                    "SELECT id, title, course, due_date, completed, completed_at FROM deadlines"
                ).fetchall()
            }
            p_dl = {
                r.id: {
                    "title": r.title,
                    "course": r.course,
                    "due_date": r.due_date,
                    "completed": r.completed,
                    "completed_at": r.completed_at,
                }
                for r in pg_conn.execute(
                    select(
                        Deadline.id,
                        Deadline.title,
                        Deadline.course,
                        Deadline.due_date,
                        Deadline.completed,
                        Deadline.completed_at,
                    )
                ).all()
            }
            summary["deadlines"] = (len(s_dl), len(p_dl))
            _compare_records("deadlines", s_dl, p_dl, mismatches)

            # 3. courses
            s_c = {
                r["code"]: {
                    "name": r["name"],
                    "url": r["url"],
                    "base_attended": int(r["base_attended"] or 0),
                    "base_missed": int(r["base_missed"] or 0),
                }
                for r in sconn.execute(
                    "SELECT code, name, url, base_attended, base_missed FROM courses"
                ).fetchall()
            }
            p_c = {
                r.code: {
                    "name": r.name,
                    "url": r.url,
                    "base_attended": r.base_attended,
                    "base_missed": r.base_missed,
                }
                for r in pg_conn.execute(
                    select(
                        Course.code,
                        Course.name,
                        Course.url,
                        Course.base_attended,
                        Course.base_missed,
                    )
                ).all()
            }
            summary["courses"] = (len(s_c), len(p_c))
            _compare_records("courses", s_c, p_c, mismatches)

            # 4. course_attendance
            s_ca = {
                r["id"]: {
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
            }
            p_ca = {
                r.id: {
                    "course_code": r.course_code,
                    "date": r.date,
                    "slot_id": r.slot_id,
                    "status": r.status,
                    "notes": r.notes,
                    "timestamp": r.timestamp,
                }
                for r in pg_conn.execute(
                    select(
                        CourseAttendance.id,
                        CourseAttendance.course_code,
                        CourseAttendance.date,
                        CourseAttendance.slot_id,
                        CourseAttendance.status,
                        CourseAttendance.notes,
                        CourseAttendance.timestamp,
                    )
                ).all()
            }
            summary["course_attendance"] = (len(s_ca), len(p_ca))
            _compare_records("course_attendance", s_ca, p_ca, mismatches)

            # 5. ritual_history
            s_rh = {
                r["date"]: {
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
            }
            p_rh = {
                r.date: {
                    "math": r.math,
                    "prob": r.prob,
                    "cp": r.cp,
                    "course": r.course,
                    "completed": r.completed,
                    "updated_at": r.updated_at,
                }
                for r in pg_conn.execute(
                    select(
                        RitualHistory.date,
                        RitualHistory.math,
                        RitualHistory.prob,
                        RitualHistory.cp,
                        RitualHistory.course,
                        RitualHistory.completed,
                        RitualHistory.updated_at,
                    )
                ).all()
            }
            summary["ritual_history"] = (len(s_rh), len(p_rh))
            _compare_records("ritual_history", s_rh, p_rh, mismatches)

            # 6. system_config
            summary["system_config"] = _verify_system_config(sconn, pg_conn, mismatches)

            # 7. inbox_items
            s_ib = {
                r["id"]: {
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
                    "SELECT id, msg_id, subject, sender, snippet, guessed_date, course, status, "
                    "created_at, updated_at, body, category, confidence, html_body, attachments "
                    "FROM inbox_items"
                ).fetchall()
            }
            p_ib = {
                r.id: {
                    "msg_id": r.msg_id,
                    "subject": r.subject,
                    "sender": r.sender,
                    "snippet": r.snippet,
                    "guessed_date": r.guessed_date,
                    "course": r.course,
                    "status": r.status,
                    "created_at": r.created_at,
                    "updated_at": r.updated_at,
                    "body": r.body,
                    "category": r.category,
                    "confidence": r.confidence,
                    "html_body": r.html_body,
                    "attachments": r.attachments,
                }
                for r in pg_conn.execute(
                    select(
                        InboxItem.id,
                        InboxItem.msg_id,
                        InboxItem.subject,
                        InboxItem.sender,
                        InboxItem.snippet,
                        InboxItem.guessed_date,
                        InboxItem.course,
                        InboxItem.status,
                        InboxItem.created_at,
                        InboxItem.updated_at,
                        InboxItem.body,
                        InboxItem.category,
                        InboxItem.confidence,
                        InboxItem.html_body,
                        InboxItem.attachments,
                    )
                ).all()
            }
            summary["inbox_items"] = (len(s_ib), len(p_ib))
            _compare_records("inbox_items", s_ib, p_ib, mismatches)

            # 8. inbox_tokens
            s_it = {
                r["id"]: {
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
            }
            p_it = {
                r.id: {
                    "access_token": r.access_token,
                    "refresh_token": r.refresh_token,
                    "token_expiry": r.token_expiry,
                    "scopes": r.scopes,
                    "created_at": r.created_at,
                    "updated_at": r.updated_at,
                }
                for r in pg_conn.execute(
                    select(
                        InboxToken.id,
                        InboxToken.access_token,
                        InboxToken.refresh_token,
                        InboxToken.token_expiry,
                        InboxToken.scopes,
                        InboxToken.created_at,
                        InboxToken.updated_at,
                    )
                ).all()
            }
            summary["inbox_tokens"] = (len(s_it), len(p_it))
            _compare_records("inbox_tokens", s_it, p_it, mismatches)

            # 9. mastered_puzzles
            s_mp = {
                r["puzzle_id"]: {
                    "title": r["title"] or "",
                    "mastered_at": r["mastered_at"],
                    "timestamp": int(r["timestamp"]),
                }
                for r in sconn.execute(
                    "SELECT puzzle_id, title, mastered_at, timestamp FROM mastered_puzzles"
                ).fetchall()
            }
            p_mp = {
                r.puzzle_id: {
                    "title": r.title,
                    "mastered_at": r.mastered_at,
                    "timestamp": r.timestamp,
                }
                for r in pg_conn.execute(
                    select(
                        MasteredPuzzle.puzzle_id,
                        MasteredPuzzle.title,
                        MasteredPuzzle.mastered_at,
                        MasteredPuzzle.timestamp,
                    )
                ).all()
            }
            summary["mastered_puzzles"] = (len(s_mp), len(p_mp))
            _compare_records("mastered_puzzles", s_mp, p_mp, mismatches)

            # 10. daily_quotes_history
            s_dq = {
                r["date"]: {
                    "text": r["text"],
                    "author": r["author"],
                    "source": r["source"],
                    "timestamp": int(r["timestamp"]),
                }
                for r in sconn.execute(
                    "SELECT date, text, author, source, timestamp FROM daily_quotes_history"
                ).fetchall()
            }
            p_dq = {
                r.date: {
                    "text": r.text,
                    "author": r.author,
                    "source": r.source,
                    "timestamp": r.timestamp,
                }
                for r in pg_conn.execute(
                    select(
                        DailyQuoteHistory.date,
                        DailyQuoteHistory.text,
                        DailyQuoteHistory.author,
                        DailyQuoteHistory.source,
                        DailyQuoteHistory.timestamp,
                    )
                ).all()
            }
            summary["daily_quotes_history"] = (len(s_dq), len(p_dq))
            _compare_records("daily_quotes_history", s_dq, p_dq, mismatches)

            # 11. quick_notes
            s_qn = {
                r["id"]: {
                    "content": r["content"],
                    "created_at": r["created_at"],
                    "timestamp": int(r["timestamp"]),
                }
                for r in sconn.execute(
                    "SELECT id, content, created_at, timestamp FROM quick_notes"
                ).fetchall()
            }
            p_qn = {
                r.id: {
                    "content": r.content,
                    "created_at": r.created_at,
                    "timestamp": r.timestamp,
                }
                for r in pg_conn.execute(
                    select(
                        QuickNote.id,
                        QuickNote.content,
                        QuickNote.created_at,
                        QuickNote.timestamp,
                    )
                ).all()
            }
            summary["quick_notes"] = (len(s_qn), len(p_qn))
            _compare_records("quick_notes", s_qn, p_qn, mismatches)

            # 12. pending_vault_ops
            s_pv = {
                int(r["id"]): {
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
            }
            p_pv = {
                r.id: {
                    "operation": r.operation,
                    "rel_path": r.rel_path,
                    "content": r.content,
                    "target_rel_path": r.target_rel_path,
                    "created_at": r.created_at,
                    "status": r.status,
                    "retry_count": r.retry_count,
                    "last_error": r.last_error,
                }
                for r in pg_conn.execute(
                    select(
                        PendingVaultOp.id,
                        PendingVaultOp.operation,
                        PendingVaultOp.rel_path,
                        PendingVaultOp.content,
                        PendingVaultOp.target_rel_path,
                        PendingVaultOp.created_at,
                        PendingVaultOp.status,
                        PendingVaultOp.retry_count,
                        PendingVaultOp.last_error,
                    )
                ).all()
            }
            summary["pending_vault_ops"] = (len(s_pv), len(p_pv))
            _compare_records("pending_vault_ops", s_pv, p_pv, mismatches)

            # 13. vault_fts -> vault_search_docs + non-null search_vector
            s_fts = {
                r["path"]: {
                    "title": r["title"] or "",
                    "scope": r["scope"] or "vault",
                    "content": r["content"] or "",
                }
                for r in sconn.execute(
                    "SELECT path, title, scope, content FROM vault_fts"
                ).fetchall()
            }
            p_fts = {
                r.path: {
                    "title": r.title,
                    "scope": r.scope,
                    "content": r.content,
                }
                for r in pg_conn.execute(
                    select(
                        VaultSearchDoc.path,
                        VaultSearchDoc.title,
                        VaultSearchDoc.scope,
                        VaultSearchDoc.content,
                    )
                ).all()
            }
            summary["vault_search_docs"] = (len(s_fts), len(p_fts))
            _compare_records("vault_search_docs", s_fts, p_fts, mismatches)
            null_tsv = pg_conn.execute(
                text("SELECT COUNT(*) FROM vault_search_docs WHERE search_vector IS NULL")
            ).scalar_one()
            if null_tsv != 0:
                mismatches.append(
                    f"vault_search_docs: {null_tsv} rows have NULL search_vector"
                )

            # 14. vault_fts_meta
            s_meta = {
                r["path"]: {
                    "mtime": float(r["mtime"]),
                    "indexed_at": float(r["indexed_at"]),
                }
                for r in sconn.execute(
                    "SELECT path, mtime, indexed_at FROM vault_fts_meta"
                ).fetchall()
            }
            p_meta = {
                r.path: {
                    "mtime": float(r.mtime),
                    "indexed_at": float(r.indexed_at),
                }
                for r in pg_conn.execute(
                    select(VaultFtsMeta.path, VaultFtsMeta.mtime, VaultFtsMeta.indexed_at)
                ).all()
            }
            summary["vault_fts_meta"] = (len(s_meta), len(p_meta))
            _compare_records(
                "vault_fts_meta",
                s_meta,
                p_meta,
                mismatches,
                float_fields=("mtime", "indexed_at"),
            )

            # 15. Active runtime JSONs -> app_state_kv
            p_kv = {
                r.key: r.value
                for r in pg_conn.execute(select(AppStateKV.key, AppStateKV.value)).all()
            }
            src_kv: Dict[str, Any] = {}
            for kv_key, rel_file in ACTIVE_JSON_MAP:
                json_path = runtime_dir / rel_file
                if not json_path.is_file():
                    mismatches.append(f"app_state_kv: missing source file {json_path}")
                    continue
                src_kv[kv_key] = json.loads(json_path.read_text(encoding="utf-8"))

            summary["app_state_kv"] = (
                len(src_kv),
                sum(1 for k in src_kv if k in p_kv),
            )
            for kv_key, sval in src_kv.items():
                if kv_key not in p_kv:
                    mismatches.append(f"app_state_kv: missing key {kv_key}")
                elif sval != p_kv[kv_key]:
                    mismatches.append(f"app_state_kv[{kv_key}]: JSON payload mismatch")
    finally:
        sconn.close()
        dispose_engines()

    return (len(mismatches) == 0), summary, mismatches


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify row-count and field-level parity between SQLite+JSON and PostgreSQL."
    )
    parser.add_argument("--sqlite-path", type=Path, default=DEFAULT_SQLITE_PATH)
    parser.add_argument("--runtime-dir", type=Path, default=DEFAULT_RUNTIME_DIR)
    parser.add_argument("--database-url", type=str, default=None)
    args = parser.parse_args(argv)

    passed, summary, mismatches = verify_parity(
        sqlite_path=args.sqlite_path,
        runtime_dir=args.runtime_dir,
        database_url=args.database_url,
    )
    print("Migration Parity Summary:")
    for table, (src_cnt, dst_cnt) in summary.items():
        status = "OK" if src_cnt == dst_cnt else "COUNT_MISMATCH"
        print(f"  {table}: sqlite/json={src_cnt}, postgres={dst_cnt} [{status}]")

    if passed:
        print("PARITY CHECK PASSED (0 mismatches)")
        return 0

    print(f"PARITY CHECK FAILED ({len(mismatches)} mismatches):")
    for msg in mismatches:
        print(f"  - {msg}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
