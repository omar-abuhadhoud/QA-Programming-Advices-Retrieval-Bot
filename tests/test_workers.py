import threading

from backend.business.embeddings import embed_records
from backend.business.videos import VideoProgress
from backend.data_access.models import QuestionInterval
from backend.workers.runner import FAILED, FINISHED, Worker


def _wait(worker: Worker, key: str) -> None:
    worker._queue.join()


def test_worker_runs_jobs_in_the_background_and_records_their_outcome():
    worker = Worker("test")
    release = threading.Event()
    ran = []

    def slow_job():
        release.wait(5)
        ran.append("a")

    assert worker.submit("a", slow_job)
    assert not worker.submit("a", slow_job)  # already queued or running
    assert worker.submit("b", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    release.set()
    _wait(worker, "b")

    assert ran == ["a"]
    assert worker.state("a").status == FINISHED
    assert worker.state("b").status == FAILED and worker.state("b").error == "boom"
    assert worker.submit("a", lambda: None)  # finished keys can run again
    _wait(worker, "a")


def test_video_is_ready_only_when_every_question_is_transcribed_refined_and_embedded():
    def progress(transcribed, refined, embedded):
        return VideoProgress(
            questions=2,
            embedded=embedded,
            transcribed=transcribed,
            transcription_pending=0,
            transcription_failed=2 - transcribed,
            refined=refined,
        )

    assert progress(2, 2, 2).is_ready
    assert not progress(1, 2, 2).is_ready
    assert not progress(2, 1, 2).is_ready
    assert not progress(2, 2, 1).is_ready


def test_embed_records_sets_vectors_in_batches():
    class FakeService:
        def __init__(self):
            self.batches = []

        def embed_texts(self, texts):
            self.batches.append(texts)
            return [[float(len(text))] for text in texts]

    intervals = [
        QuestionInterval(question_original=q, answer_refined="x", refinement_status="completed", start_seconds=i)
        for i, q in enumerate(["a", "bb", "ccc"])
    ]
    service = FakeService()
    saves = []

    done = embed_records(intervals, service, batch_size=2, on_batch=saves.append)

    assert done == 3
    assert service.batches == [
        ["question: a\nanswer: x", "question: bb\nanswer: x"],
        ["question: ccc\nanswer: x"],
    ]
    assert all(interval.embedding is not None for interval in intervals)
    assert saves == [2, 1]
