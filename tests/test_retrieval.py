from app.services import retrieval
from app.services.reranker import RerankScore


def test_indexed_question_guard_uses_token_matches_only(monkeypatch) -> None:
    def count_token_matches(_db, tokens: list[str]) -> int:
        assert tokens == ["dependency", "injection"]
        return 1

    monkeypatch.setattr(retrieval, "_count_indexed_token_matches", count_token_matches)
    monkeypatch.setattr(retrieval.settings, "indexed_question_guard_min_token_matches", 1)

    assert retrieval.has_indexed_question_keyword_match(object(), "What is dependency injection?") is True


def test_indexed_question_guard_rejects_when_required_tokens_are_missing(monkeypatch) -> None:
    monkeypatch.setattr(retrieval, "_count_indexed_token_matches", lambda _db, _tokens: 1)
    monkeypatch.setattr(retrieval.settings, "indexed_question_guard_min_token_matches", 2)

    assert retrieval.has_indexed_question_keyword_match(object(), "What is dependency injection?") is False


def test_hybrid_search_logs_top_raw_rerank_score(monkeypatch, caplog) -> None:
    class Row:
        def __init__(self, interval_id: int, semantic_score: float = 0.9, keyword_score: float = 0.1) -> None:
            self.id = interval_id
            self.semantic_score = semantic_score
            self.keyword_score = keyword_score

    class FakeInterval:
        def __init__(self, interval_id: int) -> None:
            self.id = interval_id
            self.question_original = f"Question {interval_id}"

    class FakeScalarResult:
        def __iter__(self):
            return iter([FakeInterval(1), FakeInterval(2)])

    class FakeExecuteResult:
        def __init__(self, rows: list[Row]) -> None:
            self.rows = rows

        def all(self) -> list[Row]:
            return self.rows

    class FakeDb:
        call_count = 0

        def execute(self, _query):
            self.call_count += 1
            if self.call_count == 1:
                return FakeExecuteResult([Row(1, semantic_score=0.9), Row(2, semantic_score=0.8)])
            return FakeExecuteResult([Row(1, keyword_score=0.2), Row(2, keyword_score=0.1)])

        def scalars(self, _query):
            return FakeScalarResult()

    class FakeReranker:
        def rerank(self, _query: str, _documents: list[str]) -> list[RerankScore]:
            return [RerankScore(index=0, score=0.49), RerankScore(index=1, score=0.2)]

    monkeypatch.setattr(retrieval.settings, "reranker_candidate_limit", 30)
    monkeypatch.setattr(retrieval.settings, "reranker_score_threshold", 0.5)
    monkeypatch.setattr(retrieval, "get_reranker_service", lambda: FakeReranker())

    with caplog.at_level("INFO", logger="app.services.retrieval"):
        ranked = retrieval.hybrid_search(FakeDb(), "dependency injection", [0.1, 0.2], 3)

    assert ranked == []
    message = caplog.records[-1].getMessage()
    assert "event=reranker_filter_finished" in message
    assert "reranker_acceptance_threshold=0.5" in message
    assert "reranker_highest_calculated_score=0.49" in message
    assert "reranker_highest_score_question='Question 1'" in message
    assert "reranker_highest_score_passed_threshold=False" in message
    assert "reranker_accepted_count=0" in message
    assert "highest_semantic_score=0.9" in message
    assert "highest_keyword_score=0.2" in message
    decision = retrieval.last_retrieval_decision.get()
    assert decision is not None
    assert decision.highest_calculated_rerank_score == 0.49
    assert decision.highest_rerank_question == "Question 1"
    assert decision.highest_semantic_score == 0.9
    assert decision.highest_keyword_score == 0.2
    assert decision.highest_score_passed_threshold is False
