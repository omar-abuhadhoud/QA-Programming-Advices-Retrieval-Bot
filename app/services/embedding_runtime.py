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
        "tei_sha=%s fingerprint=%s dimension=%s",
        info["model_id"],
        info["model_sha"],
        info["version"],
        info["sha"],
        stored.fingerprint,
        stored.dimension,
    )
