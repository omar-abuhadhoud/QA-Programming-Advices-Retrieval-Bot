"""Add question-level feedback.

Revision ID: 0002_question_feedback
Revises: 0001_initial_schema
Create Date: 2026-07-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_question_feedback"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "question_feedback",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_question_id", sa.Integer(), sa.ForeignKey("user_questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("score BETWEEN 1 AND 5", name="ck_question_feedback_score_1_5"),
        sa.UniqueConstraint("user_question_id", "user_id", name="uq_question_feedback_question_user"),
    )


def downgrade() -> None:
    op.drop_table("question_feedback")
