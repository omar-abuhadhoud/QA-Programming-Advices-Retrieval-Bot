"""Track video readiness and store a transcript of each answer.

Existing videos are already indexed, so they start as 'ready'; new videos
start as 'processing' until their answers are transcribed.

Revision ID: 0004_answer_transcription
Revises: 0003_chat_sessions
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_answer_transcription"
down_revision: str | None = "0003_chat_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("videos", sa.Column("status", sa.String(length=16), server_default="ready", nullable=False))
    op.alter_column("videos", "status", server_default="processing")
    op.create_check_constraint("ck_videos_status", "videos", "status IN ('processing', 'ready', 'failed')")

    op.add_column("question_intervals", sa.Column("answer_transcript", sa.Text(), nullable=True))
    op.add_column(
        "question_intervals",
        sa.Column("transcription_status", sa.String(length=16), server_default="pending", nullable=False),
    )
    op.add_column("question_intervals", sa.Column("transcription_error", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_question_intervals_transcription_status",
        "question_intervals",
        "transcription_status IN ('pending', 'completed', 'failed')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_question_intervals_transcription_status", "question_intervals", type_="check")
    op.drop_column("question_intervals", "transcription_error")
    op.drop_column("question_intervals", "transcription_status")
    op.drop_column("question_intervals", "answer_transcript")
    op.drop_constraint("ck_videos_status", "videos", type_="check")
    op.drop_column("videos", "status")
