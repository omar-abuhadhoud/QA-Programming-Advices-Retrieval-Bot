"""Drop the frequently changing embedding configuration table.

Revision ID: 0011_drop_embedding_config
Revises: 0010_gpu_runtime_metadata
Create Date: 2026-08-16

The application contract remains pinned in source and verified directly against
TEI at startup. This migration removes metadata only; neither vector column nor
any saved or user-question row is modified.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_drop_embedding_config"
down_revision: str | None = "0010_gpu_runtime_metadata"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_table("embedding_configuration")


def downgrade() -> None:
    op.create_table(
        "embedding_configuration",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("fingerprint", sa.String(length=64), nullable=False, unique=True),
        sa.Column("model_id", sa.String(length=255), nullable=False),
        sa.Column("model_revision", sa.String(length=64), nullable=False),
        sa.Column("tei_version", sa.String(length=32), nullable=False),
        sa.Column("tei_image_digest", sa.String(length=80), nullable=False),
        sa.Column("dimension", sa.Integer(), nullable=False),
        sa.Column("normalize", sa.Boolean(), nullable=False),
        sa.Column("pooling", sa.String(length=32), nullable=False),
        sa.Column("dtype", sa.String(length=32), nullable=False),
        sa.Column("max_input_length", sa.Integer(), nullable=False),
        sa.Column("truncate", sa.Boolean(), nullable=False),
        sa.Column("server_auto_truncate", sa.Boolean(), nullable=False),
        sa.Column("instruction", sa.Text(), nullable=True),
        sa.Column("preprocessing_version", sa.String(length=128), nullable=False),
        sa.Column("similarity_metric", sa.String(length=32), nullable=False),
        sa.Column("max_batch_tokens", sa.Integer(), nullable=False),
        sa.Column("max_client_batch_size", sa.Integer(), nullable=False),
        sa.Column("max_concurrent_requests", sa.Integer(), nullable=False),
        sa.Column("requested_max_batch_requests", sa.Integer(), nullable=False),
        sa.Column("effective_max_batch_requests", sa.Integer(), nullable=False),
        sa.Column("rayon_num_threads", sa.Integer(), nullable=False),
        sa.Column("omp_num_threads", sa.Integer(), nullable=False),
        sa.Column("mkl_num_threads", sa.Integer(), nullable=False),
        sa.Column("tokenization_workers", sa.Integer(), nullable=False),
        sa.Column("ready", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.execute(
        sa.text(
            """
            INSERT INTO embedding_configuration (
                id, fingerprint, model_id, model_revision, tei_version,
                tei_image_digest, dimension, normalize, pooling, dtype,
                max_input_length, truncate, server_auto_truncate, instruction,
                preprocessing_version, similarity_metric, max_batch_tokens,
                max_client_batch_size, max_concurrent_requests,
                requested_max_batch_requests, effective_max_batch_requests,
                rayon_num_threads, omp_num_threads, mkl_num_threads,
                tokenization_workers, ready
            ) VALUES (
                1,
                '444447b4facf86daef800a6b757018baaf5f206e8b3a0823fc2d0910b2c39280',
                'Qwen/Qwen3-Embedding-0.6B',
                '97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3',
                '1.9.3',
                'sha256:84bf2441cc388266613ebfe6692799db59f32b844dd95ab998ddee5eba84975a',
                1024, true, 'last_token', 'float16', 16384, false, true,
                NULL, 'question-normalization-v1', 'cosine', 16384, 128,
                512, 128, 128, 16, 16, 16, 16,
                NOT EXISTS (
                    SELECT 1 FROM question_intervals WHERE embedding IS NULL
                )
            )
            """
        )
    )
