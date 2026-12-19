from pathlib import Path

from backend.business.transcription import AudioClip, TranscriptionResult, transcribe_answers
from backend.data_access.models import QuestionInterval, Video


def _video_with_intervals(count: int) -> tuple[Video, list[QuestionInterval]]:
    video = Video(youtube_video_id="vid", title="t", url="u", status="processing")
    intervals = []
    for index in range(count):
        interval = QuestionInterval(question_original=f"q{index}", start_seconds=index * 60, end_seconds=index * 60 + 50)
        interval.id = index + 1
        intervals.append(interval)
    return video, intervals


class FakeClipper:
    def __init__(self, fail_ids: set[int] = frozenset()) -> None:
        self.fail_ids = fail_ids

    def clip(self, youtube_video_id: str, start_seconds: int, end_seconds: int | None, destination: Path) -> Path:
        if start_seconds // 60 + 1 in self.fail_ids:
            raise OSError("download failed")
        return destination


class FakeTranscriber:
    def __init__(self, texts: dict[str, str | None]) -> None:
        self.texts = texts
        self.batches: list[list[str]] = []

    def transcribe(self, clips: list[AudioClip]) -> list[TranscriptionResult]:
        self.batches.append([clip.id for clip in clips])
        results = []
        for clip in clips:
            text = self.texts.get(clip.id)
            if text is None:
                results.append(TranscriptionResult(id=clip.id, error="could not transcribe"))
            else:
                results.append(TranscriptionResult(id=clip.id, text=text))
        # Order does not matter: results are matched by id.
        return list(reversed(results))


def test_no_provider_skips_and_marks_video_ready():
    video, intervals = _video_with_intervals(2)

    summary = transcribe_answers(video, intervals, None, None)

    assert summary.skipped
    assert video.status == "ready"
    assert all(interval.answer_transcript is None for interval in intervals)


def test_all_answers_transcribed_marks_video_ready_and_batches_requests():
    video, intervals = _video_with_intervals(3)
    transcriber = FakeTranscriber({"1": " answer one ", "2": "answer two", "3": "answer three"})

    summary = transcribe_answers(video, intervals, FakeClipper(), transcriber, batch_size=2)

    assert (summary.completed, summary.failed) == (3, 0)
    assert video.status == "ready"
    assert [interval.answer_transcript for interval in intervals] == ["answer one", "answer two", "answer three"]
    assert all(interval.transcription_status == "completed" for interval in intervals)
    assert transcriber.batches == [["1", "2"], ["3"]]


def test_one_failed_answer_marks_only_it_failed_and_the_video_failed():
    video, intervals = _video_with_intervals(3)
    transcriber = FakeTranscriber({"1": "a", "2": None, "3": "c"})

    summary = transcribe_answers(video, intervals, FakeClipper(fail_ids={3}), transcriber)

    assert (summary.completed, summary.failed) == (1, 2)
    assert video.status == "failed"
    statuses = [interval.transcription_status for interval in intervals]
    assert statuses == ["completed", "failed", "failed"]
    assert intervals[1].transcription_error == "could not transcribe"
    assert "audio clip error" in intervals[2].transcription_error


def test_transcriber_crash_fails_the_whole_batch():
    video, intervals = _video_with_intervals(2)

    class BrokenTranscriber:
        def transcribe(self, clips):
            raise ConnectionError("service down")

    summary = transcribe_answers(video, intervals, FakeClipper(), BrokenTranscriber())

    assert summary.failed == 2
    assert video.status == "failed"
    assert all("service down" in interval.transcription_error for interval in intervals)
