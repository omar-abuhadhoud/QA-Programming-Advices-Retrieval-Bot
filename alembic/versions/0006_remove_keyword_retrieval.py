"""Remove keyword retrieval storage and pg_trgm support.

Revision ID: 0006_remove_keyword_retrieval
Revises: 0005_qwen3_tei_embeddings
Create Date: 2026-08-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_remove_keyword_retrieval"
down_revision: str | None = "0005_qwen3_tei_embeddings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("retrieval_results", "keyword_score")
    op.drop_index(
        "ix_question_intervals_question_normalized_trgm",
        table_name="question_intervals",
    )
    op.execute("DROP EXTENSION IF EXISTS pg_trgm")


def downgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_index(
        "ix_question_intervals_question_normalized_trgm",
        "question_intervals",
        ["question_normalized"],
        postgresql_using="gin",
        postgresql_ops={"question_normalized": "gin_trgm_ops"},
    )
    op.add_column(
        "retrieval_results",
        sa.Column("keyword_score", sa.Float(), server_default="0", nullable=False),
    )
    op.alter_column("retrieval_results", "keyword_score", server_default=None)
