import logging

from backend.core.embedding_contract import EMBEDDING_CONTRACT
from backend.core.logging import configure_logging
from backend.data_access.repositories import intervals as interval_repo
from backend.data_access.session import SessionLocal
from backend.business.embeddings import embed_records
from backend.core.config import settings
from backend.integrations.embeddings import get_embedder, verify_embedder

logger = logging.getLogger(__name__)


def reindex_saved_questions() -> int:
    """Re-embed every live record that has a transcribed answer (question and answer together)."""
    verify_embedder()
    embedder = get_embedder()

    try:
        # All replacements happen in one transaction. Readers keep seeing the
        # previous complete vector set until this transaction commits.
        with SessionLocal.begin() as db:
            intervals = interval_repo.list_all_embeddable(db)
            count = embed_records(intervals, embedder, batch_size=settings.embedding_job_batch_size)
            db.flush()
            missing = interval_repo.count_missing_embeddings(db)
            if missing:
                raise RuntimeError(f"Re-index validation failed: {missing} transcribed records have no embedding")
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
        f"Re-embedded {count} saved records with {EMBEDDING_CONTRACT.model_id} "
        f"({EMBEDDING_CONTRACT.fingerprint})."
    )


if __name__ == "__main__":
    main()
