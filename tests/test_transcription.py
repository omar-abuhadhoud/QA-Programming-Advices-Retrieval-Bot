import json

import httpx
import pytest

from backend.business.transcription import AnswerClip, TranscriptionResult, transcribe_answers
from backend.data_access.models import QuestionInterval, Video
from backend.integrations.transcription.local_service import LocalServiceTranscriber, TranscriberServiceError


def _video_with_intervals(count: int, last_open: bool = False) -> tuple[Video, list[QuestionInterval]]:
    video = Video(youtube_video_id="vid", title="t", url="https://www.youtube.com/watch?v=vid", status="processing")
    intervals = []
    for index in range(count):
        end = None if last_open and index == count - 1 else index * 60 + 50
        interval = QuestionInterval(question_original=f"q{index}", start_seconds=index * 60, end_seconds=end)
        interval.id = index + 1
        intervals.append(interval)
    return video, intervals


class FakeTranscriber:
    def __init__(self, texts: dict[str, str | None], fail_after: int | None = None) -> None:
        self.texts = texts
        self.fail_after = fail_after
        self.calls: list[tuple[str, list[AnswerClip]]] = []

    def transcribe_video(self, video_url, clips):
        self.calls.append((video_url, list(clips)))
        # Completion order, not request order: results are matched by id.
        for sent, clip in enumerate(reversed(clips)):
            if self.fail_after is not None and sent == self.fail_after:
                raise ConnectionError("stream cut")
            text = self.texts.get(clip.id)
            if text is None:
                yield TranscriptionResult(id=clip.id, error="could not transcribe")
            else:
                yield TranscriptionResult(id=clip.id, text=text)


def test_all_answers_transcribed_in_one_request_and_saved_one_by_one():
    video, intervals = _video_with_intervals(3, last_open=True)
    transcriber = FakeTranscriber({"1": " answer one ", "2": "answer two", "3": "answer three"})
    saves = []

    summary = transcribe_answers(
        video, intervals, transcriber, open_end_seconds=600, on_result=lambda: saves.append(1)
    )

    assert (summary.completed, summary.failed) == (3, 0)
    assert [interval.answer_transcript for interval in intervals] == ["answer one", "answer two", "answer three"]
    assert all(interval.transcription_status == "completed" for interval in intervals)
    assert len(saves) == 3
    url, clips = transcriber.calls[0]
    assert len(transcriber.calls) == 1 and url == video.url
    assert clips[-1] == AnswerClip(id="3", start_seconds=120, end_seconds=720)


def test_one_failed_answer_marks_only_it_failed():
    video, intervals = _video_with_intervals(3)

    summary = transcribe_answers(video, intervals, FakeTranscriber({"1": "a", "2": None, "3": "  "}))

    assert (summary.completed, summary.failed) == (1, 2)
    assert [interval.transcription_status for interval in intervals] == ["completed", "failed", "failed"]
    assert intervals[1].transcription_error == "could not transcribe"
    assert intervals[2].transcription_error == "empty transcript"


def test_job_failure_keeps_received_results_and_fails_the_rest():
    video, intervals = _video_with_intervals(3)

    summary = transcribe_answers(video, intervals, FakeTranscriber({"1": "a", "2": "b", "3": "c"}, fail_after=1))

    assert (summary.completed, summary.failed) == (1, 2)
    assert intervals[2].answer_transcript == "c"
    assert all("stream cut" in interval.transcription_error for interval in intervals[:2])


def test_service_down_marks_every_answer_failed():
    video, intervals = _video_with_intervals(2)

    class DownTranscriber:
        def transcribe_video(self, video_url, clips):
            raise ConnectionError("service unreachable")
            yield

    updates = []
    summary = transcribe_answers(video, intervals, DownTranscriber(), on_result=lambda: updates.append(1))

    assert (summary.completed, summary.failed) == (0, 2)
    assert len(updates) == 2  # failed answers count as done too
    assert all(interval.transcription_status == "failed" for interval in intervals)


CLIPS = [AnswerClip(id="1", start_seconds=0, end_seconds=50), AnswerClip(id="2", start_seconds=60, end_seconds=110)]


def _service(stream_lines: list[dict], status: int = 200, healthy: bool = True) -> LocalServiceTranscriber:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200 if healthy else 503, json={"status": "ok" if healthy else "loading"})
        assert request.url.path == "/v1/transcriptions/youtube"
        assert json.loads(request.content)["items"][0] == {"id": "1", "start": 0, "end": 50}
        if status != 200:
            return httpx.Response(status, json={"detail": "bad input"})
        return httpx.Response(200, content="\n".join(json.dumps(line) for line in stream_lines).encode())

    return LocalServiceTranscriber("http://transcriber.test/", transport=httpx.MockTransport(handler))


def test_local_service_reads_the_stream():
    transcriber = _service(
        [
            {"type": "started", "total": 2},
            {"type": "result", "id": "2", "start": 60, "end": 110, "text": "two", "error": None},
            {"type": "result", "id": "1", "start": 0, "end": 50, "text": None, "error": "no audio"},
            {"type": "done", "completed": 1, "failed": 1},
        ]
    )

    results = list(transcriber.transcribe_video("https://www.youtube.com/watch?v=vid", CLIPS))

    assert results == [TranscriptionResult(id="2", text="two"), TranscriptionResult(id="1", error="no audio")]


@pytest.mark.parametrize(
    ("lines", "status", "healthy", "message"),
    [
        ([{"type": "started", "total": 2}, {"type": "error", "message": "download failed"}], 200, True, "download failed"),
        ([{"type": "started", "total": 2}], 200, True, "stream ended"),
        ([], 400, True, "bad input"),
        ([], 200, False, "not ready"),
    ],
)
def test_local_service_raises_when_the_job_fails(lines, status, healthy, message):
    transcriber = _service(lines, status=status, healthy=healthy)

    with pytest.raises(TranscriberServiceError, match=message):
        list(transcriber.transcribe_video("https://www.youtube.com/watch?v=vid", CLIPS))
