"""Store 4096-dimension vectors (Qwen/Qwen3-Embedding-8B).

Vectors of the old size cannot be converted, so existing ones are cleared;
re-embed afterwards.

Revision ID: 0006_embedding_4096
Revises: 0005_soft_delete_intervals
Create Date: 2026-12-19
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006_embedding_4096"
down_revision: str | None = "0005_soft_delete_intervals"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE question_intervals ALTER COLUMN embedding TYPE vector(4096) USING NULL")


def downgrade() -> None:
    op.execute("ALTER TABLE question_intervals ALTER COLUMN embedding TYPE vector(1024) USING NULL")
