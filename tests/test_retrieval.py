from backend.business import retrieval
from backend.business.reranker import RerankScore


def test_embedding_search_uses_only_vector_candidates_and_logs_top_raw_rerank_score(
    monkeypatch,
    caplog,
) -> None:
    class Row:
        def __init__(self, interval_id: int, semantic_score: float) -> None:
            self.id = interval_id
            self.semantic_score = semantic_score

    class FakeInterval:
        def __init__(self, interval_id: int) -> None:
            self.id = interval_id
            self.question_original = f"Question {interval_id}"

    class FakeScalarResult:
        def __iter__(self):
            return iter([FakeInterval(1), FakeInterval(2)])

    class FakeExecuteResult:
        def all(self) -> list[Row]:
            return [Row(1, 0.9), Row(2, 0.8)]

    class FakeDb:
        def __init__(self) -> None:
            self.execute_count = 0

        def execute(self, _query):
            self.execute_count += 1
            return FakeExecuteResult()

        def scalars(self, _query):
            return FakeScalarResult()

    class FakeReranker:
        def rerank(self, _query: str, _documents: list[str]) -> list[RerankScore]:
            return [RerankScore(index=0, score=0.49), RerankScore(index=1, score=0.2)]

    monkeypatch.setattr(retrieval.settings, "reranker_provider", "deepinfra")
    monkeypatch.setattr(retrieval.settings, "reranker_candidate_limit", 30)
    monkeypatch.setattr(retrieval.settings, "reranker_score_threshold", 0.5)
    monkeypatch.setattr(retrieval, "get_reranker_service", lambda: FakeReranker())
    db = FakeDb()

    with caplog.at_level("INFO", logger="backend.business.retrieval"):
        ranked = retrieval.embedding_search(db, "dependency injection", [0.1, 0.2], 3)

    assert ranked == []
    assert db.execute_count == 1
    message = caplog.records[-1].getMessage()
    assert "event=reranker_filter_finished" in message
    assert "embedding_candidate_count=2" in message
    assert "reranker_acceptance_threshold=0.5" in message
    assert "reranker_highest_calculated_score=0.49" in message
    assert "reranker_highest_score_question='Question 1'" in message
    assert "reranker_highest_score_passed_threshold=False" in message
    assert "reranker_accepted_count=0" in message
    assert "highest_semantic_score=0.9" in message
    assert "keyword" not in message
    decision = retrieval.last_retrieval_decision.get()
    assert decision is not None
    assert decision.highest_calculated_rerank_score == 0.49
    assert decision.highest_rerank_question == "Question 1"
    assert decision.highest_semantic_score == 0.9
    assert decision.highest_score_passed_threshold is False


def test_embedding_search_logs_each_accepted_result_score(monkeypatch, caplog) -> None:
    class Row:
        def __init__(self, interval_id: int, semantic_score: float) -> None:
            self.id = interval_id
            self.semantic_score = semantic_score

    class FakeInterval:
        def __init__(self, interval_id: int) -> None:
            self.id = interval_id
            self.question_original = f"Question {interval_id}"

    class FakeDb:
        def execute(self, _query):
            class Result:
                def all(self) -> list[Row]:
                    return [Row(1, 0.9), Row(2, 0.8)]

            return Result()

        def scalars(self, _query):
            return iter([FakeInterval(1), FakeInterval(2)])

    class FakeReranker:
        def rerank(self, _query: str, _documents: list[str]) -> list[RerankScore]:
            return [RerankScore(index=0, score=0.7), RerankScore(index=1, score=0.6)]

    monkeypatch.setattr(retrieval.settings, "reranker_provider", "deepinfra")
    monkeypatch.setattr(retrieval.settings, "reranker_candidate_limit", 30)
    monkeypatch.setattr(retrieval.settings, "reranker_score_threshold", 0.5)
    monkeypatch.setattr(retrieval, "get_reranker_service", lambda: FakeReranker())

    with caplog.at_level("INFO", logger="backend.business.retrieval"):
        ranked = retrieval.embedding_search(FakeDb(), "dependency injection", [0.1, 0.2], 3)

    assert [item.reranker_score for item in ranked] == [0.7, 0.6]
    score_messages = [
        record.getMessage()
        for record in caplog.records
        if "event=retrieval_result_scored" in record.getMessage()
    ]
    assert score_messages == [
        "event=retrieval_result_scored interval_id=1 rank=1 semantic_score=0.9 reranker_score=0.7 question='Question 1'",
        "event=retrieval_result_scored interval_id=2 rank=2 semantic_score=0.8 reranker_score=0.6 question='Question 2'",
    ]


def test_without_a_reranker_results_come_in_cosine_order_and_the_reranker_is_not_called(monkeypatch) -> None:
    class Row:
        def __init__(self, interval_id: int, semantic_score: float) -> None:
            self.id = interval_id
            self.semantic_score = semantic_score

    class FakeInterval:
        def __init__(self, interval_id: int) -> None:
            self.id = interval_id
            self.question_original = f"Question {interval_id}"

    monkeypatch.setattr(retrieval.settings, "reranker_provider", "none")
    monkeypatch.setattr(
        retrieval.interval_repo, "nearest_by_embedding", lambda *_a: [Row(3, 0.9), Row(1, 0.8), Row(2, 0.7)]
    )
    monkeypatch.setattr(
        retrieval.interval_repo, "get_many_with_video", lambda *_a: [FakeInterval(1), FakeInterval(2), FakeInterval(3)]
    )
    monkeypatch.setattr(retrieval, "get_reranker_service", lambda: (_ for _ in ()).throw(AssertionError("called")))

    ranked = retrieval.embedding_search(object(), "q", [0.1], 2)

    assert [(item.interval.id, item.rank, item.semantic_score, item.reranker_score) for item in ranked] == [
        (3, 1, 0.9, None),
        (1, 2, 0.8, None),
    ]


def test_without_a_reranker_records_below_the_semantic_threshold_are_dropped(monkeypatch) -> None:
    class Row:
        def __init__(self, interval_id: int, semantic_score: float) -> None:
            self.id = interval_id
            self.semantic_score = semantic_score

    class FakeInterval:
        def __init__(self, interval_id: int) -> None:
            self.id = interval_id
            self.question_original = f"Question {interval_id}"

    monkeypatch.setattr(retrieval.settings, "reranker_provider", "none")
    monkeypatch.setattr(retrieval.settings, "semantic_score_threshold", 0.5)
    monkeypatch.setattr(
        retrieval.interval_repo, "nearest_by_embedding", lambda *_a: [Row(1, 0.7), Row(2, 0.5), Row(3, 0.2)]
    )
    monkeypatch.setattr(
        retrieval.interval_repo, "get_many_with_video", lambda *_a: [FakeInterval(1), FakeInterval(2), FakeInterval(3)]
    )

    assert [item.interval.id for item in retrieval.embedding_search(object(), "q", [0.1], 5)] == [1, 2]
    monkeypatch.setattr(retrieval.settings, "semantic_score_threshold", 0.8)
    assert retrieval.embedding_search(object(), "q", [0.1], 5) == []
