"""Remove result-level feedback.

Revision ID: 0003_remove_result_feedback
Revises: 0002_question_feedback
Create Date: 2026-07-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_remove_result_feedback"
down_revision: str | None = "0002_question_feedback"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_table("result_feedback")


def downgrade() -> None:
    op.create_table(
        "result_feedback",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("retrieval_result_id", sa.Integer(), sa.ForeignKey("retrieval_results.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("score BETWEEN 1 AND 5", name="ck_result_feedback_score_1_5"),
        sa.UniqueConstraint("retrieval_result_id", "user_id", name="uq_result_feedback_result_user"),
    )
