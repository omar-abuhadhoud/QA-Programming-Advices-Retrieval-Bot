"""Embedding worker: gives a video's records their vectors.

Only records with a transcribed answer are embedded, as question and answer
together; run it after the transcription job.
"""

import logging

from backend.business.embeddings import embed_records
from backend.business.videos import refresh_video_status
from backend.core.config import settings
from backend.data_access.repositories import intervals as interval_repo
from backend.data_access.repositories import videos as video_repo
from backend.data_access.session import SessionLocal
from backend.integrations.embeddings import get_embedder, verify_embedder
from backend.workers.runner import JobState, Worker

logger = logging.getLogger(__name__)
worker = Worker("embeddings")


def start_question_embedding(youtube_video_id: str, *, include_embedded: bool = False) -> bool:
    """Queue embedding of the video's transcribed records without a vector (or all of them). False if already queued."""
    return worker.submit(youtube_video_id, lambda: _embed_video_questions(youtube_video_id, include_embedded))


def job_state(youtube_video_id: str) -> JobState | None:
    return worker.state(youtube_video_id)


def _embed_video_questions(youtube_video_id: str, include_embedded: bool) -> None:
    verify_embedder()  # the provider must serve the model the stored vectors were made with
    with SessionLocal() as db:
        video = video_repo.get_by_youtube_id(db, youtube_video_id)
        if video is None:
            raise RuntimeError(f"Video is no longer ingested: {youtube_video_id}")
        intervals = interval_repo.list_to_embed(db, video.id, include_embedded=include_embedded)
        worker.set_total(youtube_video_id, len(intervals))

        def save_batch(count: int) -> None:
            db.commit()
            worker.add_done(youtube_video_id, count)

        try:
            embedded = embed_records(
                intervals, get_embedder(), batch_size=settings.embedding_job_batch_size, on_batch=save_batch
            )
        finally:
            progress = refresh_video_status(db, video)
            db.commit()
        logger.info(
            "event=video_questions_embedded youtube_video_id=%s embedded=%s questions=%s video_status=%s",
            youtube_video_id,
            embedded,
            progress.questions,
            video.status,
        )
