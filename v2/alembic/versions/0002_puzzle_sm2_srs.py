"""Add SM-2 spaced repetition columns to mastered_puzzles.

Revision ID: 0002_puzzle_sm2_srs
Revises: 0001_initial_schema
Create Date: 2026-12-06 21:10:00.000000
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_puzzle_sm2_srs"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "mastered_puzzles",
        sa.Column(
            "ease_factor",
            sa.Double(),
            nullable=False,
            server_default=sa.text("2.5"),
        ),
    )
    op.add_column(
        "mastered_puzzles",
        sa.Column(
            "interval_days",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
    )
    op.add_column(
        "mastered_puzzles",
        sa.Column(
            "repetitions",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "mastered_puzzles",
        sa.Column(
            "next_review_at",
            sa.BigInteger(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "mastered_puzzles",
        sa.Column(
            "last_quality",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("4"),
        ),
    )
    # Schedule existing mastered puzzles for review 1 day after their recorded timestamp
    op.execute(
        "UPDATE mastered_puzzles "
        "SET repetitions = 1, interval_days = 1, next_review_at = timestamp + 86400 "
        "WHERE next_review_at = 0"
    )
    op.create_index(
        "idx_mastered_puzzles_next_review",
        "mastered_puzzles",
        [sa.text("next_review_at ASC")],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_mastered_puzzles_next_review", table_name="mastered_puzzles")
    op.drop_column("mastered_puzzles", "last_quality")
    op.drop_column("mastered_puzzles", "next_review_at")
    op.drop_column("mastered_puzzles", "repetitions")
    op.drop_column("mastered_puzzles", "interval_days")
    op.drop_column("mastered_puzzles", "ease_factor")
