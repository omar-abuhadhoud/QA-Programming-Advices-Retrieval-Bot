import logging

from sqlalchemy import func, select

from app.core.embedding_contract import EMBEDDING_CONTRACT
from app.core.logging import configure_logging
from app.db.models import QuestionInterval
from app.db.session import SessionLocal
from app.services.embeddings import get_embedding_service

logger = logging.getLogger(__name__)


def reindex_saved_questions() -> int:
    service = get_embedding_service()
    service.verify_server()

    try:
        # All replacements happen in one transaction. Readers keep seeing the
        # previous complete vector set until this transaction commits.
        with SessionLocal.begin() as db:
            intervals = list(db.scalars(select(QuestionInterval).order_by(QuestionInterval.id)))
            batch_size = EMBEDDING_CONTRACT.max_client_batch_size
            for start in range(0, len(intervals), batch_size):
                interval_batch = intervals[start : start + batch_size]
                embeddings = service.embed_questions(
                    [interval.question_original for interval in interval_batch]
                )
                for interval, embedding in zip(interval_batch, embeddings, strict=True):
                    interval.embedding = embedding
                logger.info(
                    "event=embedding_reindex_progress completed=%s total=%s batch_size=%s",
                    start + len(interval_batch),
                    len(intervals),
                    len(interval_batch),
                )

            missing = db.scalar(
                select(func.count(QuestionInterval.id)).where(QuestionInterval.embedding.is_(None))
            )
            if missing:
                raise RuntimeError(f"Re-index validation failed: {missing} saved questions have no embedding")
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
