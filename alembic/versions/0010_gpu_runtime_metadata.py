"""Record the CUDA runtime without modifying stored embedding vectors.

Revision ID: 0010_gpu_runtime_metadata
Revises: 0009_semantic_fingerprint
Create Date: 2026-08-16

The semantic fingerprint now describes only the vector space. Input limits,
truncation policy, precision, hardware, and batching are runtime policy. This
migration updates metadata only and deliberately leaves both embedding tables
and the ready flag untouched.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_gpu_runtime_metadata"
down_revision: str | None = "0009_semantic_fingerprint"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_FINGERPRINT = "65cf39f97240f34d1b48291fc60fc8f6c9f9c1aa25577fb33f2f2921ef103517"
NEW_FINGERPRINT = "444447b4facf86daef800a6b757018baaf5f206e8b3a0823fc2d0910b2c39280"
CPU_IMAGE_DIGEST = "sha256:c26a226262ad4ff3330fb30b76653c1bb65da2fcf413b92284545a010e0a8a48"
CUDA_IMAGE_DIGEST = "sha256:84bf2441cc388266613ebfe6692799db59f32b844dd95ab998ddee5eba84975a"


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE embedding_configuration
            SET fingerprint = :fingerprint,
                tei_image_digest = :image_digest,
                dtype = 'float16',
                max_input_length = 16384,
                truncate = false,
                server_auto_truncate = true,
                max_batch_tokens = 16384,
                max_client_batch_size = 128,
                max_concurrent_requests = 512,
                requested_max_batch_requests = 128,
                effective_max_batch_requests = 128,
                tokenization_workers = 16,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = 1
            """
        ).bindparams(fingerprint=NEW_FINGERPRINT, image_digest=CUDA_IMAGE_DIGEST)
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE embedding_configuration
            SET fingerprint = :fingerprint,
                tei_image_digest = :image_digest,
                dtype = 'float32',
                max_input_length = 512,
                truncate = false,
                server_auto_truncate = true,
                max_batch_tokens = 512,
                max_client_batch_size = 16,
                max_concurrent_requests = 16,
                requested_max_batch_requests = 1,
                effective_max_batch_requests = 4,
                tokenization_workers = 16,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = 1
            """
        ).bindparams(fingerprint=OLD_FINGERPRINT, image_digest=CPU_IMAGE_DIGEST)
    )
