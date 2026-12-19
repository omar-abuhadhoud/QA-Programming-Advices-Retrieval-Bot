"""Refinement worker: the language model cleans each transcribed answer, one record per call."""

import logging

from backend.business.answer_generation import LanguageModel
from backend.business.refinement import refine_records
from backend.business.videos import refresh_video_status
from backend.core.config import settings
from backend.data_access.repositories import intervals as interval_repo
from backend.data_access.repositories import videos as video_repo
from backend.data_access.session import SessionLocal
from backend.workers.runner import JobState, Worker

logger = logging.getLogger(__name__)
worker = Worker("refinement")


def start_refinement(youtube_video_id: str, model: LanguageModel) -> bool:
    """Queue refinement of the video's transcribed records not refined yet. False if already queued."""
    return worker.submit(youtube_video_id, lambda: _refine_video(youtube_video_id, model))


def job_state(youtube_video_id: str) -> JobState | None:
    return worker.state(youtube_video_id)


def _refine_video(youtube_video_id: str, model: LanguageModel) -> None:
    with SessionLocal() as db:
        video = video_repo.get_by_youtube_id(db, youtube_video_id)
        if video is None:
            raise RuntimeError(f"Video is no longer ingested: {youtube_video_id}")
        intervals = interval_repo.list_to_refine(db, video.id)
        worker.set_total(youtube_video_id, len(intervals))

        def save_record() -> None:
            # Each record is saved as soon as it is refined.
            db.commit()
            worker.add_done(youtube_video_id)

        summary = refine_records(
            intervals,
            model,
            max_tokens=settings.refinement_max_tokens,
            concurrency=settings.refinement_concurrency,
            on_result=save_record,
        )
        progress = refresh_video_status(db, video)
        db.commit()
        logger.info(
            "event=video_records_refined youtube_video_id=%s completed=%s failed=%s refined=%s questions=%s video_status=%s",
            youtube_video_id,
            summary.completed,
            summary.failed,
            progress.refined,
            progress.questions,
            video.status,
        )
