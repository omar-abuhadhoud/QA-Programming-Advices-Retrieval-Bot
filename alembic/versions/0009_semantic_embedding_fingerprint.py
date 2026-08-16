"""Separate semantic embedding compatibility from runtime configuration.

Revision ID: 0009_semantic_fingerprint
Revises: 0008_use_all_tei_cpu_threads
Create Date: 2026-08-16

This migration changes metadata only. It deliberately does not update, clear,
delete, or re-index any stored embedding vector.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_semantic_fingerprint"
down_revision: str | None = "0008_use_all_tei_cpu_threads"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_RUNTIME_FINGERPRINT = "400c7aa9408a2f88437b2d9701984ec68a2e4b3fe158cabcc619273f37184d2c"
SEMANTIC_FINGERPRINT = "65cf39f97240f34d1b48291fc60fc8f6c9f9c1aa25577fb33f2f2921ef103517"


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE embedding_configuration
            SET fingerprint = :fingerprint,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = 1
            """
        ).bindparams(fingerprint=SEMANTIC_FINGERPRINT)
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE embedding_configuration
            SET fingerprint = :fingerprint,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = 1
            """
        ).bindparams(fingerprint=OLD_RUNTIME_FINGERPRINT)
    )
