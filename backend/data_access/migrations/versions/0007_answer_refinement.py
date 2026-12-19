"""Store a refined (cleaned) answer for each transcribed record.

The raw transcript stays as the source; the refined answer is written by the
language model and, with the original question, is what gets embedded and
given to the chat model.

Revision ID: 0007_answer_refinement
Revises: 0006_embedding_4096
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_answer_refinement"
down_revision: str | None = "0006_embedding_4096"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("question_intervals", sa.Column("answer_refined", sa.Text(), nullable=True))
    op.add_column(
        "question_intervals",
        sa.Column("refinement_status", sa.String(length=16), server_default="pending", nullable=False),
    )
    op.add_column("question_intervals", sa.Column("refinement_error", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_question_intervals_refinement_status",
        "question_intervals",
        "refinement_status IN ('pending', 'completed', 'failed')",
    )
    # Existing vectors were made from the raw transcript; they are rebuilt from the refined answer.
    op.execute("UPDATE question_intervals SET embedding = NULL")


def downgrade() -> None:
    op.drop_constraint("ck_question_intervals_refinement_status", "question_intervals", type_="check")
    op.drop_column("question_intervals", "refinement_error")
    op.drop_column("question_intervals", "refinement_status")
    op.drop_column("question_intervals", "answer_refined")
