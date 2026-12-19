"""Transcription worker: transcribes the answers of a video that are not transcribed yet."""

import logging

from backend.business.transcription import AnswerTranscriber, transcribe_answers
from backend.business.videos import refresh_video_status
from backend.core.config import settings
from backend.data_access.repositories import intervals as interval_repo
from backend.data_access.repositories import videos as video_repo
from backend.data_access.session import SessionLocal
from backend.workers.runner import JobState, Worker

logger = logging.getLogger(__name__)
# One job at a time: the provider shares one GPU between requests anyway.
worker = Worker("transcription")


def start_answer_transcription(youtube_video_id: str, transcriber: AnswerTranscriber) -> bool:
    """Queue transcription of the video's pending and failed answers. False if already queued."""
    return worker.submit(youtube_video_id, lambda: _transcribe_video_answers(youtube_video_id, transcriber))


def job_state(youtube_video_id: str) -> JobState | None:
    return worker.state(youtube_video_id)


def _transcribe_video_answers(youtube_video_id: str, transcriber: AnswerTranscriber) -> None:
    with SessionLocal() as db:
        video = video_repo.get_by_youtube_id(db, youtube_video_id)
        if video is None:
            raise RuntimeError(f"Video is no longer ingested: {youtube_video_id}")
        intervals = interval_repo.list_to_transcribe(db, video.id)
        worker.set_total(youtube_video_id, len(intervals))

        def save_answer() -> None:
            # Each answer is saved as soon as its result arrives.
            db.commit()
            worker.add_done(youtube_video_id)

        summary = transcribe_answers(
            video,
            intervals,
            transcriber,
            open_end_seconds=settings.transcription_open_end_seconds,
            on_result=save_answer,
        )
        progress = refresh_video_status(db, video)
        db.commit()
        logger.info(
            "event=video_answers_transcribed youtube_video_id=%s completed=%s failed=%s "
            "transcribed=%s questions=%s video_status=%s",
            youtube_video_id,
            summary.completed,
            summary.failed,
            progress.transcribed,
            progress.questions,
            video.status,
        )
