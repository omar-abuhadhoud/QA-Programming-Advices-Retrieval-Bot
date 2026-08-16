"""Replace legacy embeddings with the pinned Qwen3/TEI contract.

Revision ID: 0005_qwen3_tei_embeddings
Revises: 0004_rate_limit_events
Create Date: 2026-08-16

This migration deliberately destroys incompatible vectors. Saved-question text is
retained with NULL embeddings so the re-index command can regenerate it. Historical
user questions and their dependent retrieval/feedback rows are deleted because they
cannot be compared with the new embedding space.
"""

from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa
from alembic import op

revision: str = "0005_qwen3_tei_embeddings"
down_revision: str | None = "0004_rate_limit_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_DIMENSION = 4096
NEW_DIMENSION = 1024
FINGERPRINT = "537d412d57c176a58eaa428e7b6932b7bd9921649f07e777dd08e48925f810a6"
MODEL_ID = "Qwen/Qwen3-Embedding-0.6B"
MODEL_REVISION = "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"
TEI_VERSION = "1.9.3"
TEI_IMAGE_DIGEST = "sha256:c26a226262ad4ff3330fb30b76653c1bb65da2fcf413b92284545a010e0a8a48"


def upgrade() -> None:
    # Delete historical query vectors and every row derived from them via ON DELETE CASCADE.
    op.execute("DELETE FROM user_questions")

    # There is no meaningful transformation between the two embedding spaces.
    op.alter_column(
        "question_intervals",
        "embedding",
        existing_type=pgvector.sqlalchemy.Vector(OLD_DIMENSION),
        type_=pgvector.sqlalchemy.Vector(NEW_DIMENSION),
        nullable=True,
        postgresql_using=f"NULL::vector({NEW_DIMENSION})",
    )
    op.alter_column(
        "user_questions",
        "embedding",
        existing_type=pgvector.sqlalchemy.Vector(OLD_DIMENSION),
        type_=pgvector.sqlalchemy.Vector(NEW_DIMENSION),
        nullable=False,
        postgresql_using=f"NULL::vector({NEW_DIMENSION})",
    )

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
        sa.Column("max_client_batch_size", sa.Integer(), nullable=False),
        sa.Column("max_concurrent_requests", sa.Integer(), nullable=False),
        sa.Column("requested_max_batch_requests", sa.Integer(), nullable=False),
        sa.Column("effective_max_batch_requests", sa.Integer(), nullable=False),
        sa.Column("ready", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.execute(
        sa.text(
            """
            INSERT INTO embedding_configuration (
                id, fingerprint, model_id, model_revision, tei_version,
                tei_image_digest, dimension, normalize, pooling, dtype,
                max_input_length, truncate, server_auto_truncate, instruction, preprocessing_version,
                similarity_metric, max_client_batch_size, max_concurrent_requests,
                requested_max_batch_requests, effective_max_batch_requests, ready
            )
            SELECT
                1, :fingerprint, :model_id, :model_revision, :tei_version,
                :tei_image_digest, :dimension, true, 'last_token', 'float32',
                512, false, true, NULL, 'question-normalization-v1', 'cosine',
                1, 1, 1, 4,
                NOT EXISTS (SELECT 1 FROM question_intervals)
            """
        ).bindparams(
            fingerprint=FINGERPRINT,
            model_id=MODEL_ID,
            model_revision=MODEL_REVISION,
            tei_version=TEI_VERSION,
            tei_image_digest=TEI_IMAGE_DIGEST,
            dimension=NEW_DIMENSION,
        )
    )


def downgrade() -> None:
    # Downgrading cannot recover deleted legacy vectors.
    op.execute("DELETE FROM user_questions")
    op.execute("UPDATE question_intervals SET embedding = NULL")
    op.drop_table("embedding_configuration")
    op.alter_column(
        "user_questions",
        "embedding",
        existing_type=pgvector.sqlalchemy.Vector(NEW_DIMENSION),
        type_=pgvector.sqlalchemy.Vector(OLD_DIMENSION),
        nullable=False,
        postgresql_using=f"NULL::vector({OLD_DIMENSION})",
    )
    op.alter_column(
        "question_intervals",
        "embedding",
        existing_type=pgvector.sqlalchemy.Vector(NEW_DIMENSION),
        type_=pgvector.sqlalchemy.Vector(OLD_DIMENSION),
        nullable=True,
        postgresql_using=f"NULL::vector({OLD_DIMENSION})",
    )
