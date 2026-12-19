"""Drop tables nothing uses any more: user_tokens (token login removed), and user_questions and
retrieval_results (left over from the Telegram bot and /questions/ask).

Revision ID: 0010_drop_unused_tables
Revises: 0009_user_tokens
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_drop_unused_tables"
down_revision: str | None = "0009_user_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_table("user_tokens")
    op.drop_table("retrieval_results")
    op.drop_table("user_questions")


def downgrade() -> None:
    # Recreates the empty tables only; their rows are gone.
    op.create_table(
        "user_questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("question_original", sa.Text(), nullable=False),
        sa.Column("asked_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_user_questions_user_id_asked_at", "user_questions", ["user_id", "asked_at"])
    op.create_table(
        "retrieval_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_question_id", sa.Integer(), sa.ForeignKey("user_questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("interval_id", sa.Integer(), sa.ForeignKey("question_intervals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_question_id", "interval_id", name="uq_retrieval_results_question_interval"),
    )
    op.create_index("ix_retrieval_results_user_question_id_rank", "retrieval_results", ["user_question_id", "rank"])
    op.create_table(
        "user_tokens",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_user_tokens_user_id", "user_tokens", ["user_id"])
