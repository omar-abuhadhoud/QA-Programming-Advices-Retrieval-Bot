"""Use all Docker-visible CPU threads for TEI.

Revision ID: 0008_use_all_tei_cpu_threads
Revises: 0007_enable_tei_batching
Create Date: 2026-08-16

Thread counts affect floating-point execution order, so the stored embedding set is
marked not ready until it has been regenerated under the new compute contract.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_use_all_tei_cpu_threads"
down_revision: str | None = "0007_enable_tei_batching"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_FINGERPRINT = "93baa22afcb3b7f903ac14c4d8d3185f4c2edb69835ad0181eb5c940c37ae62c"
NEW_FINGERPRINT = "400c7aa9408a2f88437b2d9701984ec68a2e4b3fe158cabcc619273f37184d2c"


def upgrade() -> None:
    for column_name in (
        "rayon_num_threads",
        "omp_num_threads",
        "mkl_num_threads",
        "tokenization_workers",
    ):
        op.add_column(
            "embedding_configuration",
            sa.Column(column_name, sa.Integer(), server_default="16", nullable=False),
        )

    op.execute(
        sa.text(
            """
            UPDATE embedding_configuration
            SET fingerprint = :fingerprint,
                ready = false,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = 1
            """
        ).bindparams(fingerprint=NEW_FINGERPRINT)
    )

    for column_name in (
        "rayon_num_threads",
        "omp_num_threads",
        "mkl_num_threads",
        "tokenization_workers",
    ):
        op.alter_column("embedding_configuration", column_name, server_default=None)


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE embedding_configuration
            SET fingerprint = :fingerprint,
                ready = false,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = 1
            """
        ).bindparams(fingerprint=OLD_FINGERPRINT)
    )
    for column_name in (
        "tokenization_workers",
        "mkl_num_threads",
        "omp_num_threads",
        "rayon_num_threads",
    ):
        op.drop_column("embedding_configuration", column_name)
