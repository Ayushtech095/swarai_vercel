"""Initial schema: users, melodies, takes, take_notes

Revision ID: 0001
Revises:
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("display_name", sa.String(60), nullable=False),
        sa.Column("password_hash", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "melodies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("bpm", sa.Integer(), nullable=False),
        sa.Column("sa_midi", sa.Integer(), nullable=False),
        sa.Column("spec", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
    )
    op.create_index("ix_melodies_slug", "melodies", ["slug"], unique=True)

    op.create_table(
        "takes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("melody_id", sa.Integer(), sa.ForeignKey("melodies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("mode", sa.String(12), nullable=False),
        sa.Column("instrument", sa.String(20), nullable=True),
        sa.Column("level", sa.String(16), nullable=False),
        sa.Column("pitch_mode", sa.String(12), nullable=False),
        sa.Column("bpm", sa.Integer(), nullable=False),
        sa.Column("range_start", sa.Integer(), nullable=True),
        sa.Column("range_end", sa.Integer(), nullable=True),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("pitch_error_cents", sa.Float(), nullable=False),
        sa.Column("in_tune_ratio", sa.Float(), nullable=False),
        sa.Column("timing_error_ms", sa.Float(), nullable=True),
        sa.Column("notes_heard", sa.Integer(), nullable=False),
        sa.Column("notes_total", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_takes_created_at", "takes", ["created_at"])
    op.create_index("ix_takes_user_melody_created", "takes", ["user_id", "melody_id", "created_at"])

    op.create_table(
        "take_notes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("take_id", sa.Integer(), sa.ForeignKey("takes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("note_index", sa.Integer(), nullable=False),
        sa.Column("target_midi", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("cents", sa.Float(), nullable=True),
        sa.Column("ms", sa.Float(), nullable=True),
    )
    op.create_index("ix_take_notes_take_id", "take_notes", ["take_id"])


def downgrade() -> None:
    op.drop_table("take_notes")
    op.drop_table("takes")
    op.drop_table("melodies")
    op.drop_table("users")
