"""Transcribing the spoken answer to each indexed question.

The business rules live here and never change with the provider. One port
describes what this module needs from the outside world; adapters in
`backend/integrations/` implement it:

* `AnswerTranscriber` takes a YouTube video URL and the answer spans in it,
  fetches and cuts the audio itself, and yields one result per span as soon
  as it is ready, in any order.

Swapping providers (the local Transcriber app, a cloud API) means writing a
new adapter and changing a setting, nothing in this file.
"""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
import logging
from typing import Protocol

from backend.data_access.models import TRANSCRIPTION_COMPLETED, TRANSCRIPTION_FAILED, QuestionInterval, Video

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AnswerClip:
    """One answer span to transcribe. `id` ties the result back to its question."""

    id: str
    start_seconds: float
    end_seconds: float


@dataclass(frozen=True)
class TranscriptionResult:
    """Exactly one of `text` or `error` is set."""

    id: str
    text: str | None = None
    error: str | None = None


class AnswerTranscriber(Protocol):
    def transcribe_video(self, video_url: str, clips: Sequence[AnswerClip]) -> Iterator[TranscriptionResult]:
        """Yield one result per clip as each is ready, in any order (match by id).

        Raises if the whole job fails (service down, download failed, stream cut).
        Results already yielded before the failure stay valid.
        """
        ...


@dataclass
class TranscriptionSummary:
    completed: int = 0
    failed: int = 0


def transcribe_answers(
    video: Video,
    intervals: Sequence[QuestionInterval],
    transcriber: AnswerTranscriber,
    *,
    open_end_seconds: int = 900,
    on_result: Callable[[], None] | None = None,
) -> TranscriptionSummary:
    """Transcribe each interval's answer in one request to the provider.

    Each answer ends 'completed' or 'failed' with its reason; if the provider
    fails as a whole (down, download failed, stream cut), the answers without a
    result yet are marked failed. `on_result` runs after each answer is updated,
    so the caller can save results and count progress as they arrive.

    The last question of a video has no end; its answer is taken to run
    `open_end_seconds` past its start.
    """
    summary = TranscriptionSummary()
    waiting = {str(interval.id): interval for interval in intervals}
    if not waiting:
        return summary
    clips = [
        AnswerClip(
            id=str(interval.id),
            start_seconds=interval.start_seconds,
            end_seconds=interval.end_seconds
            if interval.end_seconds is not None and interval.end_seconds > interval.start_seconds
            else interval.start_seconds + open_end_seconds,
        )
        for interval in intervals
    ]

    try:
        for result in transcriber.transcribe_video(video.url, clips):
            interval = waiting.pop(result.id, None)
            if interval is None:
                logger.warning("event=transcription_unexpected_result id=%s", result.id)
                continue
            _apply_result(interval, result, summary)
            if on_result is not None:
                on_result()
    except Exception as exc:  # the provider failed for the whole job (down, download failed, stream cut)
        logger.warning(
            "event=transcription_job_failed youtube_video_id=%s remaining=%s error=%r",
            video.youtube_video_id,
            len(waiting),
            str(exc),
        )
        _fail_waiting(waiting, f"transcriber error: {exc}", summary, on_result)
    else:
        _fail_waiting(waiting, "transcriber returned no result for this answer", summary, on_result)

    logger.info(
        "event=transcription_finished youtube_video_id=%s completed=%s failed=%s",
        video.youtube_video_id,
        summary.completed,
        summary.failed,
    )
    return summary


def _apply_result(interval: QuestionInterval, result: TranscriptionResult, summary: TranscriptionSummary) -> None:
    if result.error or not (result.text or "").strip():
        _mark_failed(interval, result.error or "empty transcript", summary)
        return
    interval.answer_transcript = result.text.strip()
    interval.transcription_status = TRANSCRIPTION_COMPLETED
    interval.transcription_error = None
    summary.completed += 1


def _fail_waiting(
    waiting: dict[str, QuestionInterval],
    error: str,
    summary: TranscriptionSummary,
    on_result: Callable[[], None] | None,
) -> None:
    for interval in waiting.values():
        _mark_failed(interval, error, summary)
        if on_result is not None:
            on_result()


def _mark_failed(interval: QuestionInterval, error: str, summary: TranscriptionSummary) -> None:
    interval.transcription_status = TRANSCRIPTION_FAILED
    interval.transcription_error = error
    summary.failed += 1
