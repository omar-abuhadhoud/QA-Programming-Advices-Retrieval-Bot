"""Transcribing the spoken answer to each indexed question.

The business rules live here and never change with the provider. Two ports
describe what this module needs from the outside world; adapters in
`backend/integrations/` implement them:

* `AudioClipper`  cuts the audio of one answer (start..end) out of a video.
* `Transcriber`   turns a batch of audio files into text, one result per file.

Swapping providers (a local app, a cloud API) means writing a new adapter and
changing a setting, nothing in this file.
"""

from collections.abc import Sequence
from dataclasses import dataclass
import logging
from pathlib import Path
import tempfile
from typing import Protocol

from backend.data_access.models import (
    TRANSCRIPTION_COMPLETED,
    TRANSCRIPTION_FAILED,
    VIDEO_FAILED,
    VIDEO_READY,
    QuestionInterval,
    Video,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AudioClip:
    """One audio file to transcribe. `id` ties the result back to its question."""

    id: str
    path: Path
    language: str | None = None


@dataclass(frozen=True)
class TranscriptionResult:
    """Exactly one of `text` or `error` is set."""

    id: str
    text: str | None = None
    error: str | None = None


class Transcriber(Protocol):
    def transcribe(self, clips: Sequence[AudioClip]) -> list[TranscriptionResult]:
        """Transcribe all clips in one request; return one result per clip, matched by id."""
        ...


class AudioClipper(Protocol):
    def clip(self, youtube_video_id: str, start_seconds: int, end_seconds: int | None, destination: Path) -> Path:
        """Write the audio between start and end (None = to the end) to `destination` and return its path."""
        ...


@dataclass
class TranscriptionSummary:
    completed: int = 0
    failed: int = 0
    skipped: bool = False


def transcribe_answers(
    video: Video,
    intervals: Sequence[QuestionInterval],
    clipper: AudioClipper | None,
    transcriber: Transcriber | None,
    *,
    language: str | None = None,
    batch_size: int = 8,
) -> TranscriptionSummary:
    """Transcribe each interval's answer and set the video's status.

    With no provider configured, transcription is skipped and the video is
    marked ready so it can still be searched by question; its intervals stay
    'pending' and can be transcribed later. Otherwise the video is ready only
    when every answer was transcribed, and failed if any was not.
    """
    if clipper is None or transcriber is None:
        video.status = VIDEO_READY
        logger.info(
            "event=transcription_skipped reason=no_provider youtube_video_id=%s intervals=%s",
            video.youtube_video_id,
            len(intervals),
        )
        return TranscriptionSummary(skipped=True)

    summary = TranscriptionSummary()
    with tempfile.TemporaryDirectory(prefix="qa-answers-") as workdir:
        for start in range(0, len(intervals), max(batch_size, 1)):
            batch = intervals[start : start + batch_size]
            clips = _clip_batch(video, batch, clipper, Path(workdir), language, summary)
            if not clips:
                continue
            by_id = {str(interval.id): interval for interval in batch}
            try:
                results = transcriber.transcribe(clips)
            except Exception as exc:  # the provider failed for the whole batch
                logger.exception("event=transcription_batch_failed youtube_video_id=%s", video.youtube_video_id)
                for clip in clips:
                    _mark_failed(by_id[clip.id], f"transcriber error: {exc}", summary)
                continue
            _apply_results(clips, results, by_id, summary)

    video.status = VIDEO_READY if summary.failed == 0 else VIDEO_FAILED
    logger.info(
        "event=transcription_finished youtube_video_id=%s completed=%s failed=%s video_status=%s",
        video.youtube_video_id,
        summary.completed,
        summary.failed,
        video.status,
    )
    return summary


def _clip_batch(
    video: Video,
    batch: Sequence[QuestionInterval],
    clipper: AudioClipper,
    workdir: Path,
    language: str | None,
    summary: TranscriptionSummary,
) -> list[AudioClip]:
    clips: list[AudioClip] = []
    for interval in batch:
        try:
            path = clipper.clip(
                video.youtube_video_id,
                interval.start_seconds,
                interval.end_seconds,
                workdir / f"{interval.id}.audio",
            )
        except Exception as exc:
            logger.exception("event=audio_clip_failed interval_id=%s", interval.id)
            _mark_failed(interval, f"audio clip error: {exc}", summary)
            continue
        clips.append(AudioClip(id=str(interval.id), path=path, language=language))
    return clips


def _apply_results(
    clips: Sequence[AudioClip],
    results: Sequence[TranscriptionResult],
    by_id: dict[str, QuestionInterval],
    summary: TranscriptionSummary,
) -> None:
    returned = {result.id: result for result in results}
    for clip in clips:
        interval = by_id[clip.id]
        result = returned.get(clip.id)
        if result is None:
            _mark_failed(interval, "transcriber returned no result for this clip", summary)
        elif result.error or not (result.text or "").strip():
            _mark_failed(interval, result.error or "empty transcript", summary)
        else:
            interval.answer_transcript = result.text.strip()
            interval.transcription_status = TRANSCRIPTION_COMPLETED
            interval.transcription_error = None
            summary.completed += 1


def _mark_failed(interval: QuestionInterval, error: str, summary: TranscriptionSummary) -> None:
    interval.transcription_status = TRANSCRIPTION_FAILED
    interval.transcription_error = error
    summary.failed += 1
