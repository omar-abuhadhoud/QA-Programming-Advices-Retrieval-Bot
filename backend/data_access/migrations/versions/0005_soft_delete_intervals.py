"""Soft-delete question intervals instead of updating or deleting them.

A saved question is never edited: when a video's description changes, a
question that no longer matches is flagged deleted (keeping the retrievals that
point to it) and the new version is added as a new row. Only one live question
may sit at a given start time of a video.

Revision ID: 0005_soft_delete_intervals
Revises: 0004_answer_transcription
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_soft_delete_intervals"
down_revision: str | None = "0004_answer_transcription"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "question_intervals",
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("question_intervals", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.drop_constraint("uq_question_intervals_video_start", "question_intervals", type_="unique")
    op.create_index(
        "uq_question_intervals_live_video_start",
        "question_intervals",
        ["video_id", "start_seconds"],
        unique=True,
        postgresql_where=sa.text("NOT is_deleted"),
    )


def downgrade() -> None:
    op.execute("DELETE FROM question_intervals WHERE is_deleted")
    op.drop_index("uq_question_intervals_live_video_start", table_name="question_intervals")
    op.create_unique_constraint(
        "uq_question_intervals_video_start", "question_intervals", ["video_id", "start_seconds"]
    )
    op.drop_column("question_intervals", "deleted_at")
    op.drop_column("question_intervals", "is_deleted")
