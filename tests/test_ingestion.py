import logging

from backend.business.ingestion import IngestedVideo, _log_ingestion_summary, plan_sync
from backend.business.text import ParsedInterval
from backend.data_access.models import QuestionInterval


def _saved(start: int, end: int | None, question: str) -> QuestionInterval:
    return QuestionInterval(start_seconds=start, end_seconds=end, question_original=question)


def test_sync_keeps_exact_matches_adds_anything_new_or_changed_and_removes_the_rest():
    kept = _saved(0, 59, "first")
    moved = _saved(60, 119, "second")
    gone = _saved(120, None, "third")

    plan = plan_sync(
        [kept, moved, gone],
        [
            ParsedInterval(question="first", start_seconds=0, end_seconds=59),
            ParsedInterval(question="second", start_seconds=65, end_seconds=None),  # its times changed
            ParsedInterval(question="fourth", start_seconds=200, end_seconds=None),  # new
        ],
    )

    assert plan.keep == [kept]
    assert [(q.question, q.start_seconds) for q in plan.add] == [("second", 65), ("fourth", 200)]
    assert set(map(id, plan.remove)) == {id(moved), id(gone)}


def test_sync_of_an_unchanged_description_changes_nothing():
    saved = [_saved(0, 59, "a"), _saved(60, None, "b")]

    plan = plan_sync(saved, [ParsedInterval("a", 0, 59), ParsedInterval("b", 60, None)])

    assert set(map(id, plan.keep)) == set(map(id, saved))
    assert plan.add == [] and plan.remove == []


def test_sync_never_matches_one_saved_question_twice():
    plan = plan_sync([_saved(0, 59, "same")], [ParsedInterval("same", 0, 59), ParsedInterval("same", 0, 59)])

    assert len(plan.keep) == 1 and len(plan.add) == 1


def test_ingestion_summary_logs_counts_and_status(caplog) -> None:
    ingested = IngestedVideo(
        youtube_video_id="abc123",
        url="https://www.youtube.com/watch?v=abc123",
        title="Test video",
        created=True,
        intervals_added=2,
        video_status="processing",
    )

    with caplog.at_level(logging.INFO, logger="backend.business.ingestion"):
        _log_ingestion_summary(ingested)

    message = caplog.records[0].getMessage()
    assert "youtube_video_id=abc123" in message
    assert "created=True" in message
    assert "intervals_added=2" in message
