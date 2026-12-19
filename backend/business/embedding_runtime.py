import logging

from backend.data_access.session import SessionLocal
from backend.data_access.repositories import intervals as interval_repo
from backend.business.embeddings import get_embedding_service

logger = logging.getLogger(__name__)


def verify_runtime_embedding_stack() -> None:
    service = get_embedding_service()
    info = service.verify_server()
    with SessionLocal() as db:
        missing = interval_repo.count_missing_embeddings(db)
        if missing:
            raise RuntimeError(
                f"Saved-question embeddings are incomplete: {missing} questions have no vector"
            )
    logger.info(
        "event=embedding_stack_verified model=%s model_revision=%s tei_version=%s "
        "tei_sha=%s semantic_fingerprint=%s runtime_fingerprint=%s dimension=%s max_input_length=%s "
        "max_batch_tokens=%s max_client_batch_size=%s max_concurrent_requests=%s "
        "max_batch_requests=%s tokenization_workers=%s accelerator=%s dtype=%s",
        info["model_id"],
        info["model_sha"],
        info["version"],
        info["sha"],
        service.contract.fingerprint,
        service.contract.runtime_fingerprint,
        service.contract.dimension,
        info["max_input_length"],
        info["max_batch_tokens"],
        info["max_client_batch_size"],
        info["max_concurrent_requests"],
        info["max_batch_requests"],
        info["tokenization_workers"],
        service.contract.accelerator,
        info["model_dtype"],
    )
