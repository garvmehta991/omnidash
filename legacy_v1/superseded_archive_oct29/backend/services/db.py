"""
OmniDash SQLite Database Service
High-performance serverless persistence layer with Write-Ahead Logging (WAL).
Provides zero-corruption ACID transactions, indexed queries, and seamless auto-migration.
"""

import os
from backend.core.config import settings
import json
import sqlite3
import time
import logging
import threading
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional

from contextlib import contextmanager

logger = logging.getLogger("omnidash.db")


@contextmanager
def db_conn():
    """Context manager for SQLite connections that commits on success and always closes in finally."""
    conn = sqlite3.connect(settings.DB_FILE, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


_db_initialized = False
_db_init_lock = threading.Lock()


def run_migrations(conn: sqlite3.Connection):
    """Executes numbered schema migrations and updates PRAGMA user_version."""
    cursor = conn.cursor()
    cursor.execute("PRAGMA user_version;")
    current_version = cursor.fetchone()[0]

    if current_version < 1:
        # Migration 1: Ensure completed_at column exists on deadlines table
        cursor.execute("PRAGMA table_info(deadlines)")
        existing_cols = [row["name"] for row in cursor.fetchall()]
        if "completed_at" not in existing_cols:
            cursor.execute("ALTER TABLE deadlines ADD COLUMN completed_at TEXT")
        cursor.execute("PRAGMA user_version = 1;")
        conn.commit()
        logger.info("Migrated SQLite schema to version 1")

    if current_version < 2:
        # Migration 2: Ensure course_attendance table and courses baseline columns exist
        cursor.execute("PRAGMA table_info(courses)")
        course_cols = [row["name"] for row in cursor.fetchall()]
        if "base_attended" not in course_cols:
            cursor.execute("ALTER TABLE courses ADD COLUMN base_attended INTEGER DEFAULT 0")
        if "base_missed" not in course_cols:
            cursor.execute("ALTER TABLE courses ADD COLUMN base_missed INTEGER DEFAULT 0")

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS course_attendance (
                id TEXT PRIMARY KEY,
                course_code TEXT NOT NULL,
                date TEXT NOT NULL,
                slot_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'attended',
                notes TEXT DEFAULT '',
                timestamp INTEGER NOT NULL,
                UNIQUE(course_code, date, slot_id)
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_attendance_course ON course_attendance(course_code);
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_attendance_date ON course_attendance(date DESC);
        """)
        cursor.execute("PRAGMA user_version = 2;")
        conn.commit()
        logger.info("Migrated SQLite schema to version 2 (attendance tracking)")

    if current_version < 3:
        # Migration 3: quick_notes table for phone quick-capture
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS quick_notes (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                timestamp INTEGER NOT NULL
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_quick_notes_ts ON quick_notes(timestamp DESC);
        """)
        cursor.execute("PRAGMA user_version = 3;")
        conn.commit()
        logger.info("Migrated SQLite schema to version 3 (quick notes)")

    if current_version < 4:
        # Migration 4: inbox_tokens and inbox_items for Gmail event connector
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS inbox_tokens (
                id TEXT PRIMARY KEY,
                access_token TEXT NOT NULL,
                refresh_token TEXT,
                token_expiry TEXT,
                scopes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS inbox_items (
                id TEXT PRIMARY KEY,
                msg_id TEXT UNIQUE NOT NULL,
                subject TEXT NOT NULL,
                sender TEXT,
                snippet TEXT,
                guessed_date TEXT,
                course TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_inbox_items_status ON inbox_items(status, created_at DESC);
        """)
        cursor.execute("PRAGMA user_version = 4;")
        conn.commit()
        logger.info("Migrated SQLite schema to version 4 (inbox tables)")

    if current_version < 5:
        # Migration 5: mastered_puzzles table for puzzle data integrity and cross-device sync
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS mastered_puzzles (
                puzzle_id TEXT PRIMARY KEY,
                title TEXT DEFAULT '',
                mastered_at TEXT NOT NULL,
                timestamp INTEGER NOT NULL
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_mastered_puzzles_ts ON mastered_puzzles(timestamp DESC);
        """)
        cursor.execute("PRAGMA user_version = 5;")
        conn.commit()
        logger.info("Migrated SQLite schema to version 5 (mastered_puzzles)")

    if current_version < 6:
        # Migration 6: daily_quotes_history table for non-looping quote service
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS daily_quotes_history (
                date TEXT PRIMARY KEY,
                text TEXT NOT NULL,
                author TEXT NOT NULL,
                source TEXT NOT NULL,
                timestamp INTEGER NOT NULL
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_quotes_history_ts ON daily_quotes_history(timestamp DESC);
        """)
        cursor.execute("PRAGMA user_version = 6;")
        conn.commit()
        logger.info("Migrated SQLite schema to version 6 (daily_quotes_history)")

    if current_version < 7:
        # Migration 7: full email body support in inbox_items
        try:
            cursor.execute("ALTER TABLE inbox_items ADD COLUMN body TEXT;")
        except sqlite3.OperationalError:
            pass
        cursor.execute("PRAGMA user_version = 7;")
        conn.commit()
        logger.info("Migrated SQLite schema to version 7 (inbox_items full email body)")

    if current_version < 8:
        # Migration 8: category and confidence columns in inbox_items
        try:
            cursor.execute("ALTER TABLE inbox_items ADD COLUMN category TEXT DEFAULT 'academic';")
        except sqlite3.OperationalError:
            pass
        try:
            cursor.execute("ALTER TABLE inbox_items ADD COLUMN confidence TEXT DEFAULT 'medium';")
        except sqlite3.OperationalError:
            pass
        cursor.execute("PRAGMA user_version = 8;")
        conn.commit()
        logger.info("Migrated SQLite schema to version 8 (inbox_items category and confidence)")

    if current_version < 9:
        # Migration 9: html_body and attachments in inbox_items
        try:
            cursor.execute("ALTER TABLE inbox_items ADD COLUMN html_body TEXT;")
        except sqlite3.OperationalError:
            pass
        try:
            cursor.execute("ALTER TABLE inbox_items ADD COLUMN attachments TEXT DEFAULT '[]';")
        except sqlite3.OperationalError:
            pass
        cursor.execute("PRAGMA user_version = 9;")
        conn.commit()
        logger.info("Migrated SQLite schema to version 9 (html_body and attachments in inbox_items)")


def db_checkpoint() -> bool:
    """Runs WAL checkpoint to truncate WAL log file."""
    try:
        with db_conn() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        logger.debug("SQLite WAL checkpoint completed.")
        return True
    except Exception as e:
        logger.warning("WAL checkpoint failed: %s", e)
        return False


import atexit
atexit.register(db_checkpoint)


def init_db(force: bool = False):
    """Initializes schema, applies migrations, and seeds empty tables if needed."""
    global _db_initialized
    with _db_init_lock:
        if _db_initialized and not force:
            return
        _db_initialized = True

    with db_conn() as conn:
        conn.execute("PRAGMA journal_mode = WAL;")
        cursor = conn.cursor()

        # 1. Timer Sessions Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS timer_sessions (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                duration_ms INTEGER NOT NULL,
                timestamp INTEGER NOT NULL
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_timer_timestamp ON timer_sessions(timestamp DESC);
        """)

        # 2. Academic Deadlines Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS deadlines (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                course TEXT,
                due_date TEXT NOT NULL,
                completed INTEGER DEFAULT 0
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_deadlines_order ON deadlines(completed ASC, due_date ASC);
        """)

        # 3. Courses Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS courses (
                code TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                url TEXT NOT NULL
            );
        """)

        # 4. System Configuration Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS system_config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
        """)

        # 5. Daily Ritual History Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ritual_history (
                date TEXT PRIMARY KEY,
                math INTEGER DEFAULT 0,
                prob INTEGER DEFAULT 0,
                cp INTEGER DEFAULT 0,
                course INTEGER DEFAULT 0,
                completed INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_ritual_date ON ritual_history(date DESC);
        """)

        # 6. Full-Text Search Tables (FTS5) for Vault & Puzzles (Mission 15)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS vault_fts_meta (
                path TEXT PRIMARY KEY,
                mtime REAL NOT NULL,
                indexed_at REAL NOT NULL
            );
        """)
        try:
            cursor.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS vault_fts USING fts5(
                    path UNINDEXED,
                    title,
                    scope,
                    content,
                    tokenize='porter unicode61'
                );
            """)
        except Exception as e:
            logger.warning("FTS5 table creation skipped or unsupported: %s", e)

        # 7. Daily Quotes History Table (Non-looping Quote Service)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS daily_quotes_history (
                date TEXT PRIMARY KEY,
                text TEXT NOT NULL,
                author TEXT NOT NULL,
                source TEXT NOT NULL,
                timestamp INTEGER NOT NULL
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_quotes_history_ts ON daily_quotes_history(timestamp DESC);
        """)

        conn.commit()
        run_migrations(conn)

    _migrate_from_json_if_needed()


def _migrate_from_json_if_needed():
    """Imports initial seed/JSON records into SQLite if tables are empty."""
    with db_conn() as conn:
        cursor = conn.cursor()

        # Migrate timer_sessions
        cursor.execute("SELECT COUNT(*) as cnt FROM timer_sessions")
        if cursor.fetchone()["cnt"] == 0:
            json_file = settings.TIMER_SESSIONS_FILE
            if os.path.exists(json_file):
                try:
                    with open(json_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    for item in data:
                        cursor.execute(
                            "INSERT OR IGNORE INTO timer_sessions (id, label, duration_ms, timestamp) VALUES (?, ?, ?, ?)",
                            (str(item.get("id", item.get("timestamp"))), item.get("label", "Focus Session"), int(item.get("duration_ms", 0)), int(item.get("timestamp", 0)))
                        )
                    logger.info("Migrated %d timer sessions to SQLite", len(data))
                except Exception as e:
                    logger.warning("Timer session migration skipped: %s", e)

        # Migrate deadlines
        cursor.execute("SELECT COUNT(*) as cnt FROM deadlines")
        if cursor.fetchone()["cnt"] == 0:
            json_file = settings.DEADLINES_FILE
            if os.path.exists(json_file):
                try:
                    with open(json_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    for d in data:
                        comp = 1 if d.get("completed") else 0
                        comp_at = d.get("completed_at")
                        if comp and not comp_at:
                            comp_at = d.get("due_date")
                        cursor.execute(
                            "INSERT OR IGNORE INTO deadlines (id, title, course, due_date, completed, completed_at) VALUES (?, ?, ?, ?, ?, ?)",
                            (str(d.get("id")), d.get("title", ""), d.get("course", ""), d.get("due_date", ""), comp, comp_at)
                        )
                    logger.info("Migrated %d deadlines to SQLite", len(data))
                except Exception as e:
                    logger.warning("Deadlines migration skipped: %s", e)

        # Migrate courses
        cursor.execute("SELECT COUNT(*) as cnt FROM courses")
        if cursor.fetchone()["cnt"] == 0:
            json_file = settings.COURSES_FILE
            if os.path.exists(json_file):
                try:
                    with open(json_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    for code, info in data.items():
                        cursor.execute(
                            "INSERT OR REPLACE INTO courses (code, name, url) VALUES (?, ?, ?)",
                            (code, info.get("name", code), info.get("url", ""))
                        )
                    logger.info("Migrated %d courses to SQLite", len(data))
                except Exception as e:
                    logger.warning("Courses migration skipped: %s", e)



# ==============================================================================
# Timer Sessions DB API
# ==============================================================================
def db_load_timer_sessions(limit: int = 1000, offset: int = 0) -> List[Dict[str, Any]]:
    """Loads timer sessions ordered by timestamp descending."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, label, duration_ms, timestamp FROM timer_sessions ORDER BY timestamp DESC LIMIT ? OFFSET ?",
            (limit, offset)
        )
        return [dict(row) for row in cursor.fetchall()]


def db_add_timer_session(session: Dict[str, Any]) -> bool:
    """Inserts a new timer session atomically."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO timer_sessions (id, label, duration_ms, timestamp) VALUES (?, ?, ?, ?)",
            (str(session["id"]), session["label"], int(session["duration_ms"]), int(session["timestamp"]))
        )
        return True


def db_delete_timer_session(session_id: str) -> bool:
    """Deletes a session by ID."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM timer_sessions WHERE id = ?", (str(session_id),))
        return cursor.rowcount > 0


def db_clear_all_timer_sessions() -> bool:
    """Deletes all recorded timer sessions atomically."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM timer_sessions")
        return True


# ==============================================================================
# Deadlines DB API
# ==============================================================================
def is_deadline_within_retention(
    completed_at: Optional[str],
    due_date: Optional[str],
    retention_days: int = 120
) -> bool:
    """Checks if a completed deadline is within retention period (default: 120 days)."""
    val = completed_at or due_date
    if not val:
        return True
    try:
        val_clean = str(val).strip().replace("Z", "+00:00")
        if "T" not in val_clean and len(val_clean) == 10:
            val_clean += "T00:00:00"
        dt = datetime.fromisoformat(val_clean)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=settings.IST)
        now_ist = datetime.now(settings.IST)
        return (now_ist - dt) <= timedelta(days=retention_days)
    except Exception:
        return True


def db_load_deadlines(max_completed_age_days: Optional[int] = 120) -> List[Dict[str, Any]]:
    """Loads deadlines sorted by (completed ASC, due_date ASC), filtering completed events by retention window."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, title, course, due_date, completed, completed_at FROM deadlines ORDER BY completed ASC, due_date ASC"
        )
        rows = cursor.fetchall()
        result = []
        for r in rows:
            is_comp = bool(r["completed"])
            comp_at = r["completed_at"]
            due_dt = r["due_date"]
            if is_comp and max_completed_age_days is not None and max_completed_age_days > 0:
                if not is_deadline_within_retention(comp_at, due_dt, retention_days=max_completed_age_days):
                    continue
            result.append({
                "id": r["id"],
                "title": r["title"],
                "course": r["course"],
                "due_date": due_dt,
                "completed": is_comp,
                "completed_at": comp_at,
            })
        return result


def db_save_deadlines(deadlines: List[Dict[str, Any]]) -> bool:
    """Replaces all deadlines atomically while preserving completed_at timestamps."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM deadlines")
        for d in deadlines:
            comp = 1 if d.get("completed") else 0
            comp_at = d.get("completed_at")
            if comp and not comp_at:
                comp_at = d.get("due_date") or datetime.now(settings.IST).isoformat()
            elif not comp:
                comp_at = None
            cursor.execute(
                "INSERT INTO deadlines (id, title, course, due_date, completed, completed_at) VALUES (?, ?, ?, ?, ?, ?)",
                (str(d["id"]), d.get("title", ""), d.get("course", ""), d.get("due_date", ""), comp, comp_at)
            )
        return True


def db_toggle_deadline(dl_id: str) -> Optional[Dict[str, Any]]:
    """Toggles completed boolean for a deadline and sets/clears completed_at."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, title, course, due_date, completed, completed_at FROM deadlines WHERE id = ?",
            (str(dl_id),)
        )
        row = cursor.fetchone()
        if not row:
            return None
        new_status = 0 if row["completed"] else 1
        new_comp_at = datetime.now(settings.IST).isoformat() if new_status == 1 else None
        cursor.execute(
            "UPDATE deadlines SET completed = ?, completed_at = ? WHERE id = ?",
            (new_status, new_comp_at, str(dl_id))
        )
        return {
            "id": row["id"],
            "title": row["title"],
            "course": row["course"],
            "due_date": row["due_date"],
            "completed": bool(new_status),
            "completed_at": new_comp_at,
        }


def db_delete_deadline(dl_id: str) -> bool:
    """Deletes a deadline by ID."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM deadlines WHERE id = ?", (str(dl_id),))
        return cursor.rowcount > 0


# ==============================================================================
# ==============================================================================
# Courses DB API
# ==============================================================================
def db_load_courses() -> Dict[str, Any]:
    """Loads all course definitions as a dict {code: {name, url, base_attended, base_missed}}."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(courses)")
        cols = [r["name"] for r in cursor.fetchall()]
        has_base = "base_attended" in cols and "base_missed" in cols
        if has_base:
            cursor.execute("SELECT code, name, url, base_attended, base_missed FROM courses")
            rows = cursor.fetchall()
            return {
                r["code"]: {
                    "name": r["name"],
                    "url": r["url"],
                    "base_attended": int(r["base_attended"] or 0),
                    "base_missed": int(r["base_missed"] or 0),
                }
                for r in rows
            }
        else:
            cursor.execute("SELECT code, name, url FROM courses")
            rows = cursor.fetchall()
            return {r["code"]: {"name": r["name"], "url": r["url"], "base_attended": 0, "base_missed": 0} for r in rows}


def db_delete_course(course_code: str) -> bool:
    """Deletes a course definition from the courses table."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM courses WHERE code = ?", (course_code,))
        return cursor.rowcount > 0


def db_save_courses(courses: Dict[str, Any], prune_removed: bool = True) -> bool:
    """Upserts courses dictionary into courses table and prunes removed courses."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(courses)")
        cols = [r["name"] for r in cursor.fetchall()]
        has_base = "base_attended" in cols and "base_missed" in cols

        if prune_removed and courses:
            placeholders = ",".join("?" for _ in courses)
            cursor.execute(f"DELETE FROM courses WHERE code NOT IN ({placeholders})", list(courses.keys()))

        for code, info in courses.items():
            name = info.get("name", code) if isinstance(info, dict) else code
            url = info.get("url", "") if isinstance(info, dict) else str(info)
            if has_base:
                base_att = int(info.get("base_attended", 0)) if isinstance(info, dict) else 0
                base_miss = int(info.get("base_missed", 0)) if isinstance(info, dict) else 0
                cursor.execute(
                    """INSERT INTO courses (code, name, url, base_attended, base_missed)
                       VALUES (?, ?, ?, ?, ?)
                       ON CONFLICT(code) DO UPDATE SET
                           name = excluded.name,
                           url = excluded.url,
                           base_attended = CASE WHEN excluded.base_attended != 0 THEN excluded.base_attended ELSE courses.base_attended END,
                           base_missed = CASE WHEN excluded.base_missed != 0 THEN excluded.base_missed ELSE courses.base_missed END
                    """,
                    (code, name, url, base_att, base_miss),
                )
            else:
                cursor.execute(
                    "INSERT INTO courses (code, name, url) VALUES (?, ?, ?) ON CONFLICT(code) DO UPDATE SET name=excluded.name, url=excluded.url",
                    (code, name, url)
                )
        return True


# ==============================================================================
# Course Attendance DB API
# ==============================================================================
def db_log_attendance(
    course_code: str,
    date: str,
    slot_id: str,
    status: str = "attended",
    notes: str = "",
) -> Dict[str, Any]:
    """Logs or updates attendance for a specific course, date, and slot."""
    norm_status = "attended" if status.lower() == "attended" else "missed"
    rec_id = f"att-{course_code}-{date}-{slot_id}"
    now_ts = int(time.time())
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO course_attendance (id, course_code, date, slot_id, status, notes, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(course_code, date, slot_id) DO UPDATE SET
                status = excluded.status,
                notes = excluded.notes,
                timestamp = excluded.timestamp
            """,
            (rec_id, course_code, date, slot_id, norm_status, notes, now_ts),
        )
        return {
            "id": rec_id,
            "course_code": course_code,
            "date": date,
            "slot_id": slot_id,
            "status": norm_status,
            "notes": notes,
            "timestamp": now_ts,
        }


def db_toggle_attendance(course_code: str, date: str, slot_id: str) -> Dict[str, Any]:
    """Cycles attendance for a slot: unlogged -> attended -> missed -> unlogged."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, status FROM course_attendance WHERE course_code = ? AND date = ? AND slot_id = ?",
            (course_code, date, slot_id),
        )
        row = cursor.fetchone()
        if not row:
            return db_log_attendance(course_code, date, slot_id, status="attended")
        elif row["status"] == "attended":
            return db_log_attendance(course_code, date, slot_id, status="missed")
        else:
            cursor.execute(
                "DELETE FROM course_attendance WHERE course_code = ? AND date = ? AND slot_id = ?",
                (course_code, date, slot_id),
            )
            return {
                "id": None,
                "course_code": course_code,
                "date": date,
                "slot_id": slot_id,
                "status": "unlogged",
                "deleted": True,
            }


def db_delete_attendance(
    course_code: Optional[str] = None,
    date: Optional[str] = None,
    slot_id: Optional[str] = None,
    record_id: Optional[str] = None,
) -> bool:
    """Deletes an attendance record by record_id or by course_code, date, slot_id."""
    with db_conn() as conn:
        cursor = conn.cursor()
        if record_id:
            cursor.execute("DELETE FROM course_attendance WHERE id = ?", (record_id,))
        elif course_code:
            query = "DELETE FROM course_attendance WHERE course_code = ?"
            params = [course_code]
            if date:
                query += " AND date = ?"
                params.append(date)
            if slot_id:
                query += " AND slot_id = ?"
                params.append(slot_id)
            cursor.execute(query, tuple(params))
        else:
            return False
        return cursor.rowcount > 0


def db_get_attendance_records(
    course_code: Optional[str] = None,
    date: Optional[str] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """Fetches attendance records with optional filtering by course and/or date."""
    with db_conn() as conn:
        cursor = conn.cursor()
        query = "SELECT id, course_code, date, slot_id, status, notes, timestamp FROM course_attendance"
        params: List[Any] = []
        conds = []
        if course_code:
            conds.append("course_code = ?")
            params.append(course_code)
        if date:
            conds.append("date = ?")
            params.append(date)
        if conds:
            query += " WHERE " + " AND ".join(conds)
        query += " ORDER BY date DESC, timestamp DESC LIMIT ?"
        params.append(limit)
        cursor.execute(query, tuple(params))
        return [dict(r) for r in cursor.fetchall()]


def db_get_attendance_counts_by_course() -> Dict[str, Dict[str, int]]:
    """Aggregates attended and missed counts grouped by course_code."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT course_code,
                   SUM(CASE WHEN status = 'attended' THEN 1 ELSE 0 END) as attended_cnt,
                   SUM(CASE WHEN status = 'missed' THEN 1 ELSE 0 END) as missed_cnt
            FROM course_attendance
            GROUP BY course_code
        """)
        rows = cursor.fetchall()
        return {
            r["course_code"]: {
                "attended": int(r["attended_cnt"] or 0),
                "missed": int(r["missed_cnt"] or 0),
            }
            for r in rows
        }


def db_update_course_baseline(course_code: str, base_attended: int, base_missed: int) -> bool:
    """Updates baseline attendance numbers for a course."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE courses SET base_attended = ?, base_missed = ? WHERE code = ?",
            (int(base_attended), int(base_missed), course_code),
        )
        return cursor.rowcount > 0


# ==============================================================================
# Quick Notes DB API (Mission E3)
# ==============================================================================
def db_add_quick_note(content: str) -> Dict[str, Any]:
    """Saves a quick note into SQLite quick_notes."""
    now_dt = datetime.now()
    now_ts = int(time.time())
    note_id = f"note-{now_ts}-{uuid.uuid4().hex[:8]}"
    created_at = now_dt.strftime("%Y-%m-%d %H:%M:%S")
    with db_conn() as conn:
        conn.execute(
            "INSERT INTO quick_notes (id, content, created_at, timestamp) VALUES (?, ?, ?, ?)",
            (note_id, content.strip(), created_at, now_ts),
        )
    return {
        "id": note_id,
        "content": content.strip(),
        "created_at": created_at,
        "timestamp": now_ts,
    }


def db_get_quick_notes(limit: int = 50) -> List[Dict[str, Any]]:
    """Retrieves recent quick notes ordered by timestamp descending."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, content, created_at, timestamp FROM quick_notes ORDER BY timestamp DESC LIMIT ?",
            (limit,),
        )
        return [dict(row) for row in cursor.fetchall()]


def db_delete_quick_note(note_id: str) -> bool:
    """Deletes a quick note by id."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM quick_notes WHERE id = ?", (note_id,))
        return cursor.rowcount > 0



# ==============================================================================
# Daily Ritual Commitments & Streak DB API
# ==============================================================================
def db_get_ritual_history() -> Dict[str, bool]:
    """Returns map of date -> bool indicating whether all 4 tasks were completed."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT date, completed FROM ritual_history ORDER BY date ASC")
        return {r["date"]: bool(r["completed"]) for r in cursor.fetchall()}


def db_calculate_ritual_streak(as_of_date: Optional[str] = None) -> int:
    """Calculates consecutive streak of ritual completion up to as_of_date."""
    if not as_of_date:
        as_of_date = datetime.now(settings.IST).strftime("%Y-%m-%d")

    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT date FROM ritual_history WHERE completed = 1")
        completed_dates = {r["date"] for r in cursor.fetchall()}

    streak = 0
    cur_date = datetime.strptime(as_of_date, "%Y-%m-%d").date()

    if as_of_date in completed_dates:
        streak += 1
        cur_date -= timedelta(days=1)
    else:
        # Today's ritual is still in progress; streak continues if yesterday was completed
        cur_date -= timedelta(days=1)

    while cur_date.strftime("%Y-%m-%d") in completed_dates:
        streak += 1
        cur_date -= timedelta(days=1)

    return streak


def db_get_ritual_status(target_date: Optional[str] = None) -> Dict[str, Any]:
    """Retrieves ritual checklist status and computed streak for target date (default: today IST)."""
    if not target_date:
        target_date = datetime.now(settings.IST).strftime("%Y-%m-%d")

    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT date, math, prob, cp, course, completed, updated_at FROM ritual_history WHERE date = ?",
            (target_date,)
        )
        row = cursor.fetchone()

    if row:
        commitments = {
            "math": bool(row["math"]),
            "prob": bool(row["prob"]),
            "cp": bool(row["cp"]),
            "course": bool(row["course"]),
        }
    else:
        commitments = {"math": False, "prob": False, "cp": False, "course": False}

    count = sum(1 for v in commitments.values() if v)
    completed = (count == 4)
    streak = db_calculate_ritual_streak(target_date)
    history = db_get_ritual_history()

    return {
        "date": target_date,
        "commitments": commitments,
        "count": count,
        "completed": completed,
        "streak": streak,
        "history": history
    }


def db_save_ritual_status(
    target_date: Optional[str] = None,
    math: bool = False,
    prob: bool = False,
    cp: bool = False,
    course: bool = False
) -> Dict[str, Any]:
    """Upserts ritual checklist status for target date, dual-writes to JSON backup, and returns updated payload."""
    if not target_date:
        target_date = datetime.now(settings.IST).strftime("%Y-%m-%d")

    m = 1 if math else 0
    p = 1 if prob else 0
    c = 1 if cp else 0
    co = 1 if course else 0
    comp = 1 if (m and p and c and co) else 0
    now_iso = datetime.now(settings.IST).isoformat()

    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO ritual_history (date, math, prob, cp, course, completed, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(date) DO UPDATE SET
                math = excluded.math,
                prob = excluded.prob,
                cp = excluded.cp,
                course = excluded.course,
                completed = excluded.completed,
                updated_at = excluded.updated_at
            """,
            (target_date, m, p, c, co, comp, now_iso)
        )

    return db_get_ritual_status(target_date)


# ==============================================================================
# System Configuration DB API
# ==============================================================================
def db_get_config(key: str, default: Any = None) -> Any:
    """Reads a JSON or string value from system_config table."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM system_config WHERE key = ?", (str(key),))
        row = cursor.fetchone()
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except Exception:
            return row["value"]


def db_set_config(key: str, value: Any) -> bool:
    """Saves a JSON-serializable value to system_config table."""
    with db_conn() as conn:
        cursor = conn.cursor()
        val_str = json.dumps(value) if not isinstance(value, str) else value
        cursor.execute(
            "INSERT INTO system_config (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (str(key), val_str)
        )
        return True


# ==============================================================================
# Inbox Tokens & Items DB API (Phase 6 Email Connector)
# ==============================================================================


def db_save_inbox_token(token_data: Dict[str, Any]) -> bool:
    """Saves or updates OAuth token credentials for the Gmail connector."""
    now = datetime.now().isoformat()
    token_id = str(token_data.get("id", "primary"))
    access_token = str(token_data.get("access_token", ""))
    refresh_token = str(token_data.get("refresh_token", ""))
    token_expiry = str(token_data.get("token_expiry", ""))
    scopes = str(token_data.get("scopes", "https://www.googleapis.com/auth/gmail.readonly"))
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """INSERT INTO inbox_tokens (id, access_token, refresh_token, token_expiry, scopes, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                   access_token = excluded.access_token,
                   refresh_token = COALESCE(NULLIF(excluded.refresh_token, ''), inbox_tokens.refresh_token),
                   token_expiry = excluded.token_expiry,
                   scopes = excluded.scopes,
                   updated_at = excluded.updated_at""",
            (token_id, access_token, refresh_token, token_expiry, scopes, now, now)
        )
        return True


def db_get_inbox_token(token_id: str = "primary") -> Optional[Dict[str, Any]]:
    """Retrieves OAuth token credentials for the Gmail connector."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, access_token, refresh_token, token_expiry, scopes, created_at, updated_at FROM inbox_tokens WHERE id = ?", (token_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def db_delete_inbox_token(token_id: str = "primary") -> bool:
    """Removes stored OAuth credentials (disconnects Gmail)."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM inbox_tokens WHERE id = ?", (token_id,))
        return True


def db_save_inbox_item(item: Dict[str, Any]) -> bool:
    """Saves or ignores a parsed inbox event candidate (deduplicated by msg_id)."""
    now = datetime.now().isoformat()
    item_id = str(item.get("id") or uuid.uuid4().hex[:12])
    msg_id = str(item.get("msg_id", ""))
    if not msg_id:
        return False
    subject = str(item.get("subject", "Untitled Event"))
    sender = str(item.get("sender", ""))
    snippet = str(item.get("snippet", ""))
    body = str(item.get("body") or snippet)
    html_body = str(item.get("html_body") or "")
    raw_att = item.get("attachments")
    if isinstance(raw_att, list):
        attachments_json = json.dumps(raw_att)
    elif isinstance(raw_att, str):
        attachments_json = raw_att
    else:
        attachments_json = "[]"
    guessed_date = str(item.get("guessed_date") or "")
    course = str(item.get("course", ""))
    category = str(item.get("category", "academic"))
    confidence = str(item.get("confidence", "medium"))
    status = str(item.get("status", "pending"))

    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, body, html_body, attachments FROM inbox_items WHERE msg_id = ?", (msg_id,))
        existing = cursor.fetchone()
        if existing:
            update_fields = []
            params = []
            if body and not existing["body"]:
                update_fields.append("body = ?")
                params.append(body)
            if html_body and not existing["html_body"]:
                update_fields.append("html_body = ?")
                params.append(html_body)
            if attachments_json and attachments_json != "[]" and (not existing["attachments"] or existing["attachments"] == "[]"):
                update_fields.append("attachments = ?")
                params.append(attachments_json)
            if update_fields:
                update_fields.append("updated_at = ?")
                params.append(now)
                params.append(existing["id"])
                cursor.execute(f"UPDATE inbox_items SET {', '.join(update_fields)} WHERE id = ?", tuple(params))
            return False

        cursor.execute(
            """INSERT INTO inbox_items (id, msg_id, subject, sender, snippet, body, html_body, attachments, guessed_date, course, category, confidence, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (item_id, msg_id, subject, sender, snippet, body, html_body, attachments_json, guessed_date, course, category, confidence, status, now, now)
        )
        return True


def db_has_inbox_item(msg_id: str) -> bool:
    """Checks whether an inbox item with the given msg_id already exists in the database."""
    if not msg_id:
        return False
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM inbox_items WHERE msg_id = ? LIMIT 1", (msg_id,))
        return cursor.fetchone() is not None


def db_get_existing_inbox_msg_ids(msg_ids: List[str]) -> set:
    """Returns a set of msg_ids that already exist in the database."""
    if not msg_ids:
        return set()
    with db_conn() as conn:
        cursor = conn.cursor()
        existing = set()
        for i in range(0, len(msg_ids), 500):
            chunk = msg_ids[i:i+500]
            placeholders = ",".join("?" for _ in chunk)
            cursor.execute(f"SELECT msg_id FROM inbox_items WHERE msg_id IN ({placeholders})", chunk)
            for row in cursor.fetchall():
                existing.add(row[0])
        return existing


def _format_inbox_row(row: sqlite3.Row) -> Dict[str, Any]:
    """Helper to convert sqlite3.Row to Dict with parsed attachments JSON."""
    d = dict(row)
    att = d.get("attachments")
    if isinstance(att, str):
        try:
            d["attachments"] = json.loads(att)
        except Exception:
            d["attachments"] = []
    elif not isinstance(att, list):
        d["attachments"] = []
    return d


def db_list_inbox_items(status: str = "pending", limit: int = 50) -> List[Dict[str, Any]]:
    """Lists inbox candidates by status ordered by newest first."""
    with db_conn() as conn:
        cursor = conn.cursor()
        select_cols = (
            "id, msg_id, subject, sender, snippet, COALESCE(body, snippet) AS body, "
            "COALESCE(html_body, '') AS html_body, COALESCE(attachments, '[]') AS attachments, "
            "guessed_date, course, COALESCE(category, 'academic') AS category, "
            "COALESCE(confidence, 'medium') AS confidence, status, created_at, updated_at"
        )
        if status == "all":
            cursor.execute(f"SELECT {select_cols} FROM inbox_items ORDER BY created_at DESC LIMIT ?", (limit,))
        else:
            cursor.execute(f"SELECT {select_cols} FROM inbox_items WHERE status = ? ORDER BY created_at DESC LIMIT ?", (status, limit))
        return [_format_inbox_row(row) for row in cursor.fetchall()]


def db_get_inbox_item(item_id: str) -> Optional[Dict[str, Any]]:
    """Retrieves an inbox candidate by ID."""
    with db_conn() as conn:
        cursor = conn.cursor()
        select_cols = (
            "id, msg_id, subject, sender, snippet, COALESCE(body, snippet) AS body, "
            "COALESCE(html_body, '') AS html_body, COALESCE(attachments, '[]') AS attachments, "
            "guessed_date, course, COALESCE(category, 'academic') AS category, "
            "COALESCE(confidence, 'medium') AS confidence, status, created_at, updated_at"
        )
        cursor.execute(f"SELECT {select_cols} FROM inbox_items WHERE id = ?", (item_id,))
        row = cursor.fetchone()
        return _format_inbox_row(row) if row else None


def db_update_inbox_item_status(item_id: str, status: str) -> bool:
    """Updates status of an inbox candidate (pending -> saved | dismissed)."""
    now = datetime.now().isoformat()
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE inbox_items SET status = ?, updated_at = ? WHERE id = ?",
            (status, now, item_id)
        )
        return cursor.rowcount > 0


# -----------------------------------------------------------------------------
# Mastered Puzzles Helpers (Phase 7 - Data Integrity)
# -----------------------------------------------------------------------------

def db_list_mastered_puzzles() -> List[Dict[str, Any]]:
    """Lists all mastered puzzles from SQLite ordered by most recently mastered."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT puzzle_id, title, mastered_at, timestamp FROM mastered_puzzles ORDER BY timestamp DESC")
        return [dict(row) for row in cursor.fetchall()]


def db_get_mastered_puzzle_ids() -> List[str]:
    """Returns set/list of all mastered puzzle IDs from SQLite."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT puzzle_id FROM mastered_puzzles ORDER BY timestamp DESC")
        return [row["puzzle_id"] for row in cursor.fetchall()]


def db_is_puzzle_mastered(puzzle_id: str) -> bool:
    """Checks if a puzzle is marked as mastered in SQLite."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM mastered_puzzles WHERE puzzle_id = ?", (puzzle_id,))
        return cursor.fetchone() is not None


def db_set_puzzle_mastered(puzzle_id: str, title: str = "", mastered: bool = True) -> bool:
    """Marks or unmarks a puzzle as mastered in SQLite."""
    from backend.services.puzzles import migrate_legacy_puzzle_identifier
    stable_id = migrate_legacy_puzzle_identifier(puzzle_id) or puzzle_id

    with db_conn() as conn:
        cursor = conn.cursor()
        if mastered:
            now_iso = datetime.now().isoformat()
            now_ts = int(time.time())
            cursor.execute(
                """INSERT INTO mastered_puzzles (puzzle_id, title, mastered_at, timestamp)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(puzzle_id) DO UPDATE SET title = excluded.title, mastered_at = excluded.mastered_at, timestamp = excluded.timestamp""",
                (stable_id, title, now_iso, now_ts)
            )
        else:
            cursor.execute("DELETE FROM mastered_puzzles WHERE puzzle_id = ?", (stable_id,))
        return True


def db_bulk_sync_mastered_puzzles(raw_identifiers: List[Any]) -> List[str]:
    """
    Syncs/merges a list of client mastered puzzle identifiers (which may include legacy titles or IDs)
    into SQLite, and returns the full set of current mastered puzzle IDs.
    """
    from backend.services.puzzles import migrate_legacy_puzzle_identifier, load_quant_puzzles
    puzzles = load_quant_puzzles()
    puzzles_by_id = {p["id"]: p for p in puzzles}

    now_iso = datetime.now().isoformat()
    now_ts = int(time.time())

    with db_conn() as conn:
        cursor = conn.cursor()
        for raw_id in (raw_identifiers or []):
            stable_id = migrate_legacy_puzzle_identifier(raw_id, puzzles)
            if stable_id:
                title = puzzles_by_id.get(stable_id, {}).get("title", "")
                cursor.execute(
                    """INSERT OR IGNORE INTO mastered_puzzles (puzzle_id, title, mastered_at, timestamp)
                       VALUES (?, ?, ?, ?)""",
                    (stable_id, title, now_iso, now_ts)
                )

        cursor.execute("SELECT puzzle_id FROM mastered_puzzles ORDER BY timestamp DESC")
        return [row["puzzle_id"] for row in cursor.fetchall()]


# -----------------------------------------------------------------------------
# Daily Quotes History DB API (Non-looping Daily Quote Service)
# -----------------------------------------------------------------------------

def db_get_daily_quote(date_str: str) -> Optional[Dict[str, Any]]:
    """Retrieves saved daily quote for a specific date (YYYY-MM-DD)."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT date, text, author, source, timestamp FROM daily_quotes_history WHERE date = ?",
            (date_str,)
        )
        row = cursor.fetchone()
        return dict(row) if row else None


def db_save_daily_quote(date_str: str, text: str, author: str, source: str = "curated") -> bool:
    """Saves or updates daily quote for a given date."""
    now_ts = int(time.time())
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO daily_quotes_history (date, text, author, source, timestamp)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(date) DO UPDATE SET
                text = excluded.text,
                author = excluded.author,
                source = excluded.source,
                timestamp = excluded.timestamp
        """, (date_str, text, author, source, now_ts))
        return True


def db_get_recent_quote_texts(limit: int = 180) -> List[str]:
    """Returns a list of quote texts served in recent history to prevent looping."""
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT text FROM daily_quotes_history ORDER BY timestamp DESC LIMIT ?",
            (limit,)
        )
        return [row["text"] for row in cursor.fetchall()]



