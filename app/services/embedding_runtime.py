import logging

from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.db.models import QuestionInterval
from app.services.embedding_registry import assert_embedding_configuration
from app.services.embeddings import get_embedding_service

logger = logging.getLogger(__name__)


def verify_runtime_embedding_stack() -> None:
    service = get_embedding_service()
    info = service.verify_server()
    with SessionLocal() as db:
        stored = assert_embedding_configuration(db)
        missing = db.scalar(
            select(func.count(QuestionInterval.id)).where(QuestionInterval.embedding.is_(None))
        )
        if missing:
            raise RuntimeError(
                f"Embedding configuration is marked ready but {missing} saved questions have no vector"
            )
    logger.info(
        "event=embedding_stack_verified model=%s model_revision=%s tei_version=%s "
        "tei_sha=%s semantic_fingerprint=%s runtime_fingerprint=%s dimension=%s max_input_length=%s "
        "max_batch_tokens=%s max_client_batch_size=%s max_concurrent_requests=%s "
        "tokenization_workers=%s rayon_num_threads=%s omp_num_threads=%s mkl_num_threads=%s",
        info["model_id"],
        info["model_sha"],
        info["version"],
        info["sha"],
        stored.fingerprint,
        service.contract.runtime_fingerprint,
        stored.dimension,
        info["max_input_length"],
        info["max_batch_tokens"],
        info["max_client_batch_size"],
        info["max_concurrent_requests"],
        info["tokenization_workers"],
        service.contract.rayon_num_threads,
        service.contract.omp_num_threads,
        service.contract.mkl_num_threads,
    )
