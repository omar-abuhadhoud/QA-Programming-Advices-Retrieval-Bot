from app.services import retrieval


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
