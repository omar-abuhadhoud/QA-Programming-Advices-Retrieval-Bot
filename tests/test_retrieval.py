from app.services import retrieval
from app.services.reranker import RerankScore


def test_retrieve_intervals_uses_no_query_embedding(monkeypatch) -> None:
    monkeypatch.setattr(retrieval.settings, "embedding_dim", 4)
    monkeypatch.setattr(retrieval, "reranker_search", lambda db, query, limit: [])

    user_question, ranked = retrieval.retrieve_intervals(object(), "  Dependency Injection?  ", 3)

    assert ranked == []
    assert user_question.question_normalized == "dependency injection"
    assert user_question.embedding == [0.0, 0.0, 0.0, 0.0]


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


def test_reranker_search_reranks_every_database_interval(monkeypatch, caplog) -> None:
    class FakeInterval:
        def __init__(self, interval_id: int) -> None:
            self.id = interval_id
            self.question_original = f"Question {interval_id}"

    class FakeScalarResult:
        def __iter__(self):
            return iter([FakeInterval(1), FakeInterval(2)])

    class FakeDb:
        def scalars(self, _query):
            return FakeScalarResult()

    class FakeReranker:
        def rerank(self, _query: str, documents: list[str]) -> list[RerankScore]:
            assert documents == ["Question 1", "Question 2"]
            return [RerankScore(index=0, score=0.49), RerankScore(index=1, score=0.2)]

    monkeypatch.setattr(retrieval.settings, "reranker_score_threshold", 0.5)
    monkeypatch.setattr(retrieval, "get_reranker_service", lambda: FakeReranker())

    with caplog.at_level("INFO", logger="app.services.retrieval"):
        ranked = retrieval.reranker_search(FakeDb(), "dependency injection", 3)

    assert ranked == []
    message = caplog.records[-1].getMessage()
    assert "event=reranker_filter_finished" in message
    assert "mode=reranker_only" in message
    assert "database_candidate_count=2" in message
    assert "reranker_acceptance_threshold=0.5" in message
    assert "reranker_highest_calculated_score=0.49" in message
    assert "reranker_highest_score_question='Question 1'" in message
    assert "reranker_highest_score_passed_threshold=False" in message
    assert "reranker_accepted_count=0" in message
    decision = retrieval.last_retrieval_decision.get()
    assert decision is not None
    assert decision.highest_calculated_rerank_score == 0.49
    assert decision.highest_rerank_question == "Question 1"
    assert decision.highest_semantic_score is None
    assert decision.highest_keyword_score is None
    assert decision.highest_score_passed_threshold is False
