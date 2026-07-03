"""Initial schema for level-one hybrid QA bot.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-06-28
"""

from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EMBEDDING_DIM = 4096


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("external_user_id", sa.String(length=128), nullable=False),
        sa.Column("telegram_chat_id", sa.String(length=128), nullable=True),
        sa.Column("username", sa.String(length=255), nullable=True),
        sa.Column("first_name", sa.String(length=255), nullable=True),
        sa.Column("last_name", sa.String(length=255), nullable=True),
        sa.Column("language_code", sa.String(length=16), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("source", "external_user_id", name="uq_users_source_external_user_id"),
    )

    op.create_table(
        "videos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("youtube_video_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "question_intervals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("video_id", sa.Integer(), sa.ForeignKey("videos.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_original", sa.Text(), nullable=False),
        sa.Column("question_normalized", sa.Text(), nullable=False),
        sa.Column("start_seconds", sa.Integer(), nullable=False),
        sa.Column("end_seconds", sa.Integer(), nullable=True),
        sa.Column("embedding", pgvector.sqlalchemy.Vector(EMBEDDING_DIM), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("video_id", "start_seconds", name="uq_question_intervals_video_start"),
    )
    op.create_index(
        "ix_question_intervals_question_normalized_trgm",
        "question_intervals",
        ["question_normalized"],
        postgresql_using="gin",
        postgresql_ops={"question_normalized": "gin_trgm_ops"},
    )

    op.create_table(
        "user_questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_original", sa.Text(), nullable=False),
        sa.Column("question_normalized", sa.Text(), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.Vector(EMBEDDING_DIM), nullable=False),
        sa.Column("asked_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_user_questions_user_id_asked_at", "user_questions", ["user_id", "asked_at"])

    op.create_table(
        "retrieval_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_question_id", sa.Integer(), sa.ForeignKey("user_questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("interval_id", sa.Integer(), sa.ForeignKey("question_intervals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("semantic_score", sa.Float(), nullable=False),
        sa.Column("keyword_score", sa.Float(), nullable=False),
        sa.Column("final_score", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_question_id", "interval_id", name="uq_retrieval_results_question_interval"),
    )
    op.create_index("ix_retrieval_results_user_question_id_rank", "retrieval_results", ["user_question_id", "rank"])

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


def downgrade() -> None:
    op.drop_table("result_feedback")
    op.drop_index("ix_retrieval_results_user_question_id_rank", table_name="retrieval_results")
    op.drop_table("retrieval_results")
    op.drop_index("ix_user_questions_user_id_asked_at", table_name="user_questions")
    op.drop_table("user_questions")
    op.drop_index("ix_question_intervals_question_normalized_trgm", table_name="question_intervals")
    op.drop_table("question_intervals")
    op.drop_table("videos")
    op.drop_table("users")
