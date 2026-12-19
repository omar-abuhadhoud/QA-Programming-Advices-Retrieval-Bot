"""Chat turns, and sessions ordered by their last activity.

chat_sessions.updated_at (never used) becomes last_active_at: when a message
was last sent in the session. chat_turns holds each question and its answer.

Revision ID: 0008_chat_turns
Revises: 0007_answer_refinement
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_chat_turns"
down_revision: str | None = "0007_answer_refinement"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_chat_sessions_user_id_updated_at", table_name="chat_sessions")
    op.alter_column("chat_sessions", "updated_at", new_column_name="last_active_at")
    op.create_index("ix_chat_sessions_user_id_last_active_at", "chat_sessions", ["user_id", "last_active_at"])
    op.create_index("ix_chat_sessions_user_id_created_at", "chat_sessions", ["user_id", "created_at"])
    op.create_table(
        "chat_turns",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "session_id", sa.Integer(), sa.ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_chat_turns_session_id_id", "chat_turns", ["session_id", "id"])


def downgrade() -> None:
    op.drop_index("ix_chat_turns_session_id_id", table_name="chat_turns")
    op.drop_table("chat_turns")
    op.drop_index("ix_chat_sessions_user_id_created_at", table_name="chat_sessions")
    op.drop_index("ix_chat_sessions_user_id_last_active_at", table_name="chat_sessions")
    op.alter_column("chat_sessions", "last_active_at", new_column_name="updated_at")
    op.create_index("ix_chat_sessions_user_id_updated_at", "chat_sessions", ["user_id", "updated_at"])
