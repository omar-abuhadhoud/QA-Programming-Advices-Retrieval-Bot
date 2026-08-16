"""Enable bounded multi-input TEI batching.

Revision ID: 0007_enable_tei_batching
Revises: 0006_remove_keyword_retrieval
Create Date: 2026-08-16

The model and semantic preprocessing are unchanged. The operational embedding
contract changes from singleton requests to batches of at most 16 inputs, so the
stored set is marked not ready until the re-index command regenerates it.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_enable_tei_batching"
down_revision: str | None = "0006_remove_keyword_retrieval"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_FINGERPRINT = "537d412d57c176a58eaa428e7b6932b7bd9921649f07e777dd08e48925f810a6"
NEW_FINGERPRINT = "93baa22afcb3b7f903ac14c4d8d3185f4c2edb69835ad0181eb5c940c37ae62c"


def upgrade() -> None:
    op.add_column(
        "embedding_configuration",
        sa.Column("max_batch_tokens", sa.Integer(), server_default="512", nullable=False),
    )
    op.execute(
        sa.text(
            """
            UPDATE embedding_configuration
            SET fingerprint = :fingerprint,
                max_batch_tokens = 512,
                max_client_batch_size = 16,
                max_concurrent_requests = 16,
                ready = false,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = 1
            """
        ).bindparams(fingerprint=NEW_FINGERPRINT)
    )
    op.alter_column("embedding_configuration", "max_batch_tokens", server_default=None)


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE embedding_configuration
            SET fingerprint = :fingerprint,
                max_client_batch_size = 1,
                max_concurrent_requests = 1,
                ready = false,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = 1
            """
        ).bindparams(fingerprint=OLD_FINGERPRINT)
    )
    op.drop_column("embedding_configuration", "max_batch_tokens")
