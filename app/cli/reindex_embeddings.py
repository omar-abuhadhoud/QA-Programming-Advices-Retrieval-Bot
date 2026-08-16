import logging

from sqlalchemy import func, select

from app.core.embedding_contract import EMBEDDING_CONTRACT
from app.core.logging import configure_logging
from app.db.models import EmbeddingConfiguration, QuestionInterval
from app.db.session import SessionLocal
from app.services.embedding_registry import assert_embedding_configuration
from app.services.embeddings import get_embedding_service

logger = logging.getLogger(__name__)


def reindex_saved_questions() -> int:
    service = get_embedding_service()
    service.verify_server()

    # Publish not-ready first. Any running application process will reject search
    # while the replacement set is incomplete.
    with SessionLocal.begin() as db:
        stored = assert_embedding_configuration(db, require_ready=False)
        stored.ready = False

    try:
        with SessionLocal.begin() as db:
            stored = db.scalar(
                select(EmbeddingConfiguration)
                .where(EmbeddingConfiguration.id == 1)
                .with_for_update()
            )
            if stored is None or stored.fingerprint != EMBEDDING_CONTRACT.fingerprint:
                raise RuntimeError("Embedding configuration changed while re-indexing")

            intervals = list(db.scalars(select(QuestionInterval).order_by(QuestionInterval.id)))
            for position, interval in enumerate(intervals, start=1):
                interval.embedding = service.embed_question(interval.question_original)
                if position % 25 == 0:
                    logger.info(
                        "event=embedding_reindex_progress completed=%s total=%s",
                        position,
                        len(intervals),
                    )

            missing = db.scalar(
                select(func.count(QuestionInterval.id)).where(QuestionInterval.embedding.is_(None))
            )
            if missing:
                raise RuntimeError(f"Re-index validation failed: {missing} saved questions have no embedding")
            stored.ready = True
            count = len(intervals)
    except Exception:
        logger.exception("event=embedding_reindex_failed fingerprint=%s", EMBEDDING_CONTRACT.fingerprint)
        raise

    logger.info(
        "event=embedding_reindex_finished count=%s fingerprint=%s dimension=%s",
        count,
        EMBEDDING_CONTRACT.fingerprint,
        EMBEDDING_CONTRACT.dimension,
    )
    return count


def main() -> None:
    configure_logging()
    count = reindex_saved_questions()
    print(
        f"Re-embedded {count} saved questions with {EMBEDDING_CONTRACT.model_id} "
        f"({EMBEDDING_CONTRACT.fingerprint})."
    )


if __name__ == "__main__":
    main()
