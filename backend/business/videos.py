"""A video's readiness, derived from the state of its questions."""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from backend.data_access.models import VIDEO_PROCESSING, VIDEO_READY, Video
from backend.data_access.repositories import intervals as interval_repo


@dataclass(frozen=True)
class VideoProgress:
    questions: int
    embedded: int
    transcribed: int
    transcription_pending: int
    transcription_failed: int
    refined: int

    @property
    def is_ready(self) -> bool:
        return self.questions == self.transcribed == self.refined == self.embedded


def video_progress(db: Session, video: Video) -> VideoProgress:
    row = interval_repo.progress_for_video(db, video.id)
    return VideoProgress(
        questions=row.total,
        embedded=row.embedded,
        transcribed=row.transcribed,
        transcription_pending=row.pending,
        transcription_failed=row.failed,
        refined=row.refined,
    )


def refresh_video_status(db: Session, video: Video) -> VideoProgress:
    """Ready once every record is transcribed, refined and embedded; processing until then.

    Only ready videos are searched. A failed step does not fail the video: the
    reason is kept on each question, and the step can be run again.
    """
    db.flush()
    progress = video_progress(db, video)
    video.status = VIDEO_READY if progress.is_ready else VIDEO_PROCESSING
    return progress
