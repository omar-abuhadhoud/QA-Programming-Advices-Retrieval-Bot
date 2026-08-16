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
        "tei_version": EMBEDDING_CONTRACT.tei_version,
        "tei_image_digest": EMBEDDING_CONTRACT.tei_image_digest,
        "dimension": EMBEDDING_CONTRACT.dimension,
        "normalize": EMBEDDING_CONTRACT.normalize,
        "pooling": EMBEDDING_CONTRACT.pooling,
        "dtype": EMBEDDING_CONTRACT.dtype,
        "max_input_length": EMBEDDING_CONTRACT.max_input_length,
        "truncate": EMBEDDING_CONTRACT.truncate,
        "server_auto_truncate": EMBEDDING_CONTRACT.server_auto_truncate,
        "instruction": EMBEDDING_CONTRACT.instruction,
        "preprocessing_version": EMBEDDING_CONTRACT.preprocessing_version,
        "similarity_metric": EMBEDDING_CONTRACT.similarity_metric,
        "max_batch_tokens": EMBEDDING_CONTRACT.max_batch_tokens,
        "max_client_batch_size": EMBEDDING_CONTRACT.max_client_batch_size,
        "max_concurrent_requests": EMBEDDING_CONTRACT.max_concurrent_requests,
        "requested_max_batch_requests": EMBEDDING_CONTRACT.requested_max_batch_requests,
        "effective_max_batch_requests": EMBEDDING_CONTRACT.effective_max_batch_requests,
        "rayon_num_threads": EMBEDDING_CONTRACT.rayon_num_threads,
        "omp_num_threads": EMBEDDING_CONTRACT.omp_num_threads,
        "mkl_num_threads": EMBEDDING_CONTRACT.mkl_num_threads,
        "tokenization_workers": EMBEDDING_CONTRACT.tokenization_workers,
    }
    mismatches = [
        f"{name}: expected {value!r}, got {getattr(stored, name, None)!r}"
        for name, value in expected.items()
        if getattr(stored, name, None) != value
    ]
    if mismatches:
        raise RuntimeError(
            "Stored embeddings are incompatible with the runtime embedding contract: "
            + "; ".join(mismatches)
        )
    if require_ready and not stored.ready:
        raise RuntimeError(
            "Saved-question embeddings are not ready; run the Qwen3 re-embedding command"
        )
    return stored
