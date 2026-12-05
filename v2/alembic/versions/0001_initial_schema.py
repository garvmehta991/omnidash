"""Initial OmniDash v2 PostgreSQL 16 schema (19 tables + GIN TSVECTOR).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-11-26 08:45:00.000000
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "timer_sessions",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("duration_ms", sa.BigInteger(), nullable=False),
        sa.Column("timestamp", sa.BigInteger(), nullable=False),
        sa.Column("mode", sa.Text(), server_default=sa.text("'focus'"), nullable=False),
        sa.Column("course_code", sa.Text(), nullable=True),
        sa.Column("ritual_category", sa.Text(), nullable=True),
        sa.Column(
            "laps_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("xp_awarded", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_timer_timestamp", "timer_sessions", [sa.text("timestamp DESC")], unique=False)
    op.create_index("idx_timer_mode", "timer_sessions", ["mode"], unique=False)
    op.create_index("idx_timer_course_code", "timer_sessions", ["course_code"], unique=False)

    op.create_table(
        "deadlines",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("course", sa.Text(), nullable=True),
        sa.Column("due_date", sa.Text(), nullable=False),
        sa.Column("completed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("completed_at", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_deadlines_order",
        "deadlines",
        [sa.text("completed ASC"), sa.text("due_date ASC")],
        unique=False,
    )

    op.create_table(
        "courses",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("base_attended", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("base_missed", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.PrimaryKeyConstraint("code"),
    )

    op.create_table(
        "course_attendance",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("course_code", sa.Text(), nullable=False),
        sa.Column("date", sa.Text(), nullable=False),
        sa.Column("slot_id", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'attended'"), nullable=False),
        sa.Column("notes", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("timestamp", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("course_code", "date", "slot_id", name="uq_course_attendance_slot"),
    )
    op.create_index("idx_attendance_course", "course_attendance", ["course_code"], unique=False)
    op.create_index("idx_attendance_date", "course_attendance", [sa.text("date DESC")], unique=False)

    op.create_table(
        "ritual_history",
        sa.Column("date", sa.Text(), nullable=False),
        sa.Column("math", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("prob", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("cp", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("course", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("completed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("date"),
    )
    op.create_index("idx_ritual_date", "ritual_history", [sa.text("date DESC")], unique=False)

    op.create_table(
        "system_config",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key"),
    )

    op.create_table(
        "inbox_items",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("msg_id", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("sender", sa.Text(), nullable=True),
        sa.Column("snippet", sa.Text(), nullable=True),
        sa.Column("guessed_date", sa.Text(), nullable=True),
        sa.Column("course", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("category", sa.Text(), server_default=sa.text("'academic'"), nullable=False),
        sa.Column("confidence", sa.Text(), server_default=sa.text("'medium'"), nullable=False),
        sa.Column("html_body", sa.Text(), nullable=True),
        sa.Column(
            "attachments",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("msg_id"),
    )
    op.create_index(
        "idx_inbox_items_status",
        "inbox_items",
        ["status", sa.text("created_at DESC")],
        unique=False,
    )

    op.create_table(
        "inbox_tokens",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("access_token", sa.Text(), nullable=False),
        sa.Column("refresh_token", sa.Text(), nullable=True),
        sa.Column("token_expiry", sa.Text(), nullable=True),
        sa.Column("scopes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "mastered_puzzles",
        sa.Column("puzzle_id", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("mastered_at", sa.Text(), nullable=False),
        sa.Column("timestamp", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("puzzle_id"),
    )
    op.create_index(
        "idx_mastered_puzzles_ts", "mastered_puzzles", [sa.text("timestamp DESC")], unique=False
    )

    op.create_table(
        "daily_quotes_history",
        sa.Column("date", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("author", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("timestamp", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("date"),
    )
    op.create_index(
        "idx_quotes_history_ts",
        "daily_quotes_history",
        [sa.text("timestamp DESC")],
        unique=False,
    )

    op.create_table(
        "quick_notes",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("timestamp", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_quick_notes_ts", "quick_notes", [sa.text("timestamp DESC")], unique=False
    )

    op.create_table(
        "pending_vault_ops",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("operation", sa.Text(), nullable=False),
        sa.Column("rel_path", sa.Text(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=True),
        sa.Column("target_rel_path", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("retry_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_pending_vault_status", "pending_vault_ops", ["status"], unique=False)

    op.create_table(
        "vault_search_docs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("mtime", sa.Double(), nullable=True),
        sa.Column("indexed_at", sa.Double(), nullable=True),
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(
                "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
                "setweight(to_tsvector('english', coalesce(content, '')), 'B')",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("path"),
    )
    op.create_index("idx_vault_search_docs_scope", "vault_search_docs", ["scope"], unique=False)
    op.create_index(
        "idx_vault_search_docs_tsv",
        "vault_search_docs",
        ["search_vector"],
        unique=False,
        postgresql_using="gin",
    )

    op.create_table(
        "vault_fts_meta",
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("mtime", sa.Double(), nullable=False),
        sa.Column("indexed_at", sa.Double(), nullable=False),
        sa.PrimaryKeyConstraint("path"),
    )

    op.create_table(
        "app_state_kv",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column(
            "value",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key"),
    )

    op.create_table(
        "timetable_events",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("course_code", sa.Text(), nullable=True),
        sa.Column("category", sa.Text(), server_default=sa.text("'study'"), nullable=False),
        sa.Column("color", sa.Text(), server_default=sa.text("'#00ff88'"), nullable=False),
        sa.Column("day_of_week", sa.Integer(), nullable=True),
        sa.Column("event_date", sa.Date(), nullable=True),
        sa.Column("start_minutes", sa.Integer(), nullable=False),
        sa.Column("end_minutes", sa.Integer(), nullable=False),
        sa.Column("is_recurring", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("recurrence_rule", sa.Text(), nullable=True),
        sa.Column("location", sa.Text(), nullable=True),
        sa.Column("instructor", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "start_minutes >= 0 AND start_minutes < 1440", name="ck_timetable_start_minutes"
        ),
        sa.CheckConstraint(
            "end_minutes > start_minutes AND end_minutes <= 1440",
            name="ck_timetable_end_minutes",
        ),
        sa.CheckConstraint(
            "day_of_week IS NULL OR (day_of_week >= 0 AND day_of_week <= 6)",
            name="ck_timetable_day_of_week",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_timetable_day_start", "timetable_events", ["day_of_week", "start_minutes"], unique=False
    )
    op.create_index(
        "idx_timetable_date_start", "timetable_events", ["event_date", "start_minutes"], unique=False
    )

    op.create_table(
        "projects",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("health_url", sa.Text(), nullable=True),
        sa.Column("category", sa.Text(), server_default=sa.text("'web'"), nullable=False),
        sa.Column(
            "tech_stack",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("display_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("is_pinned", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("last_status", sa.Text(), server_default=sa.text("'unknown'"), nullable=False),
        sa.Column("last_status_code", sa.Integer(), nullable=True),
        sa.Column("last_latency_ms", sa.Integer(), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "arena_xp_ledger",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_ref_id", sa.Text(), nullable=True),
        sa.Column("xp_delta", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_arena_xp_created_at", "arena_xp_ledger", [sa.text("created_at DESC")], unique=False
    )
    op.create_index("idx_arena_xp_source", "arena_xp_ledger", ["source"], unique=False)

    op.create_table(
        "arena_profile_stats",
        sa.Column("id", sa.Text(), server_default=sa.text("'default'"), nullable=False),
        sa.Column("xp_total", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("level", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("streak_days", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("longest_streak", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("last_active_date", sa.Text(), nullable=True),
        sa.Column(
            "stats_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("arena_profile_stats")
    op.drop_index("idx_arena_xp_source", table_name="arena_xp_ledger")
    op.drop_index("idx_arena_xp_created_at", table_name="arena_xp_ledger")
    op.drop_table("arena_xp_ledger")
    op.drop_table("projects")
    op.drop_index("idx_timetable_date_start", table_name="timetable_events")
    op.drop_index("idx_timetable_day_start", table_name="timetable_events")
    op.drop_table("timetable_events")
    op.drop_table("app_state_kv")
    op.drop_table("vault_fts_meta")
    op.drop_index("idx_vault_search_docs_tsv", table_name="vault_search_docs", postgresql_using="gin")
    op.drop_index("idx_vault_search_docs_scope", table_name="vault_search_docs")
    op.drop_table("vault_search_docs")
    op.drop_index("idx_pending_vault_status", table_name="pending_vault_ops")
    op.drop_table("pending_vault_ops")
    op.drop_index("idx_quick_notes_ts", table_name="quick_notes")
    op.drop_table("quick_notes")
    op.drop_index("idx_quotes_history_ts", table_name="daily_quotes_history")
    op.drop_table("daily_quotes_history")
    op.drop_index("idx_mastered_puzzles_ts", table_name="mastered_puzzles")
    op.drop_table("mastered_puzzles")
    op.drop_table("inbox_tokens")
    op.drop_index("idx_inbox_items_status", table_name="inbox_items")
    op.drop_table("inbox_items")
    op.drop_table("system_config")
    op.drop_index("idx_ritual_date", table_name="ritual_history")
    op.drop_table("ritual_history")
    op.drop_index("idx_attendance_date", table_name="course_attendance")
    op.drop_index("idx_attendance_course", table_name="course_attendance")
    op.drop_table("course_attendance")
    op.drop_table("courses")
    op.drop_index("idx_deadlines_order", table_name="deadlines")
    op.drop_table("deadlines")
    op.drop_index("idx_timer_course_code", table_name="timer_sessions")
    op.drop_index("idx_timer_mode", table_name="timer_sessions")
    op.drop_index("idx_timer_timestamp", table_name="timer_sessions")
    op.drop_table("timer_sessions")
