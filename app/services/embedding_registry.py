from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.embedding_contract import EMBEDDING_CONTRACT
from app.db.models import EmbeddingConfiguration


def assert_embedding_configuration(db: Session, *, require_ready: bool = True) -> EmbeddingConfiguration:
    stored = db.scalar(select(EmbeddingConfiguration).where(EmbeddingConfiguration.id == 1))
    if stored is None:
        raise RuntimeError(
            "Embedding configuration metadata is missing; apply the database migrations"
        )
    expected = {
        "fingerprint": EMBEDDING_CONTRACT.fingerprint,
        "model_id": EMBEDDING_CONTRACT.model_id,
        "model_revision": EMBEDDING_CONTRACT.model_revision,
        "dimension": EMBEDDING_CONTRACT.dimension,
        "normalize": EMBEDDING_CONTRACT.normalize,
        "pooling": EMBEDDING_CONTRACT.pooling,
        "max_input_length": EMBEDDING_CONTRACT.max_input_length,
        "truncate": EMBEDDING_CONTRACT.truncate,
        "instruction": EMBEDDING_CONTRACT.instruction,
        "preprocessing_version": EMBEDDING_CONTRACT.preprocessing_version,
        "similarity_metric": EMBEDDING_CONTRACT.similarity_metric,
    }
    mismatches = [
        f"{name}: expected {value!r}, got {getattr(stored, name, None)!r}"
        for name, value in expected.items()
        if getattr(stored, name, None) != value
    ]
    if mismatches:
        raise RuntimeError(
            "Stored embeddings are incompatible with the semantic embedding contract: "
            + "; ".join(mismatches)
        )
    if require_ready and not stored.ready:
        raise RuntimeError(
            "Saved-question embeddings are not ready; run the Qwen3 re-embedding command"
        )
    return stored
