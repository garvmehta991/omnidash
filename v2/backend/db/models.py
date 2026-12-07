"""
SQLAlchemy 2.x Declarative ORM Models for OmniDash v2 (PostgreSQL 16).

Covers:
  - All 14 legacy SQLite tables (with v2 extensions on `timer_sessions` and
    `TSVECTOR` + GIN full-text search on `vault_search_docs` + `vault_fts_meta`)
  - Runtime JSON key-value store (`app_state_kv` JSONB)
  - v2 feature tables (`timetable_events`, `projects`, `arena_xp_ledger`,
    `arena_profile_stats`)
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Double,
    Identity,
    Index,
    Integer,
    LargeBinary,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base for all OmniDash v2 PostgreSQL tables."""


class TimerSession(Base):
    __tablename__ = "timer_sessions"
    __table_args__ = (
        Index("idx_timer_timestamp", text("timestamp DESC")),
        Index("idx_timer_mode", "mode"),
        Index("idx_timer_course_code", "course_code"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    duration_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    timestamp: Mapped[int] = mapped_column(BigInteger, nullable=False)
    mode: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'focus'"))
    course_code: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ritual_category: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    laps_json: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    xp_awarded: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Deadline(Base):
    __tablename__ = "deadlines"
    __table_args__ = (
        Index("idx_deadlines_order", text("completed ASC"), text("due_date ASC")),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    course: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    due_date: Mapped[str] = mapped_column(Text, nullable=False)
    completed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    completed_at: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class Course(Base):
    __tablename__ = "courses"

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    base_attended: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    base_missed: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))


class CourseAttendance(Base):
    __tablename__ = "course_attendance"
    __table_args__ = (
        UniqueConstraint("course_code", "date", "slot_id", name="uq_course_attendance_slot"),
        Index("idx_attendance_course", "course_code"),
        Index("idx_attendance_date", text("date DESC")),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    course_code: Mapped[str] = mapped_column(Text, nullable=False)
    date: Mapped[str] = mapped_column(Text, nullable=False)
    slot_id: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'attended'"))
    notes: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    timestamp: Mapped[int] = mapped_column(BigInteger, nullable=False)


class RitualHistory(Base):
    __tablename__ = "ritual_history"
    __table_args__ = (
        Index("idx_ritual_date", text("date DESC")),
    )

    date: Mapped[str] = mapped_column(Text, primary_key=True)
    math: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    prob: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    cp: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    course: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    completed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)


class SystemConfig(Base):
    __tablename__ = "system_config"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class InboxItem(Base):
    __tablename__ = "inbox_items"
    __table_args__ = (
        Index("idx_inbox_items_status", "status", text("created_at DESC")),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    msg_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    sender: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    snippet: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    guessed_date: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    course: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pending'"))
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'academic'"))
    confidence: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'medium'"))
    html_body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    attachments: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )


class InboxToken(Base):
    __tablename__ = "inbox_tokens"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    access_token: Mapped[str] = mapped_column(Text, nullable=False)
    refresh_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    token_expiry: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    scopes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)


class MasteredPuzzle(Base):
    __tablename__ = "mastered_puzzles"
    __table_args__ = (
        Index("idx_mastered_puzzles_ts", text("timestamp DESC")),
        Index("idx_mastered_puzzles_next_review", text("next_review_at ASC")),
    )

    puzzle_id: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    mastered_at: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ease_factor: Mapped[float] = mapped_column(Double, nullable=False, server_default=text("2.5"))
    interval_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    repetitions: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    next_review_at: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    last_quality: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("4"))


class DailyQuoteHistory(Base):
    __tablename__ = "daily_quotes_history"
    __table_args__ = (
        Index("idx_quotes_history_ts", text("timestamp DESC")),
    )

    date: Mapped[str] = mapped_column(Text, primary_key=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    author: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp: Mapped[int] = mapped_column(BigInteger, nullable=False)


class QuickNote(Base):
    __tablename__ = "quick_notes"
    __table_args__ = (
        Index("idx_quick_notes_ts", text("timestamp DESC")),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp: Mapped[int] = mapped_column(BigInteger, nullable=False)


class PendingVaultOp(Base):
    __tablename__ = "pending_vault_ops"
    __table_args__ = (
        Index("idx_pending_vault_status", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    operation: Mapped[str] = mapped_column(Text, nullable=False)
    rel_path: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)
    target_rel_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pending'"))
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class VaultSearchDoc(Base):
    __tablename__ = "vault_search_docs"
    __table_args__ = (
        Index("idx_vault_search_docs_scope", "scope"),
        Index("idx_vault_search_docs_tsv", "search_vector", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    path: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    mtime: Mapped[Optional[float]] = mapped_column(Double, nullable=True)
    indexed_at: Mapped[Optional[float]] = mapped_column(Double, nullable=True)
    search_vector: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
            "setweight(to_tsvector('english', coalesce(content, '')), 'B')",
            persisted=True,
        ),
        nullable=False,
    )


class VaultFtsMeta(Base):
    __tablename__ = "vault_fts_meta"

    path: Mapped[str] = mapped_column(Text, primary_key=True)
    mtime: Mapped[float] = mapped_column(Double, nullable=False)
    indexed_at: Mapped[float] = mapped_column(Double, nullable=False)


class AppStateKV(Base):
    __tablename__ = "app_state_kv"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TimetableEvent(Base):
    __tablename__ = "timetable_events"
    __table_args__ = (
        CheckConstraint(
            "start_minutes >= 0 AND start_minutes < 1440",
            name="ck_timetable_start_minutes",
        ),
        CheckConstraint(
            "end_minutes > start_minutes AND end_minutes <= 1440",
            name="ck_timetable_end_minutes",
        ),
        CheckConstraint(
            "day_of_week IS NULL OR (day_of_week >= 0 AND day_of_week <= 6)",
            name="ck_timetable_day_of_week",
        ),
        Index("idx_timetable_day_start", "day_of_week", "start_minutes"),
        Index("idx_timetable_date_start", "event_date", "start_minutes"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    course_code: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'study'"))
    color: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'#00ff88'"))
    day_of_week: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    event_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    start_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    end_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    is_recurring: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    recurrence_rule: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    location: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    instructor: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    url: Mapped[str] = mapped_column(Text, nullable=False)
    health_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'web'"))
    tech_stack: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    is_pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    last_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'unknown'")
    )
    last_status_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    last_latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ArenaXpLedger(Base):
    __tablename__ = "arena_xp_ledger"
    __table_args__ = (
        Index("idx_arena_xp_created_at", text("created_at DESC")),
        Index("idx_arena_xp_source", "source"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    source_ref_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    xp_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ArenaProfileStats(Base):
    __tablename__ = "arena_profile_stats"

    id: Mapped[str] = mapped_column(
        Text, primary_key=True, server_default=text("'default'")
    )
    xp_total: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    level: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    streak_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    longest_streak: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    last_active_date: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    stats_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
