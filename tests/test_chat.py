from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.api.dependencies import current_user, get_db
from backend.api.main import app
from backend.api.routers import chat as chat_router
from backend.business import chat
from backend.business.retrieval import RankedInterval
from backend.data_access.models import QuestionInterval, Video


def _ranked(answer_refined, interval_id=1, score=0.7):
    record = QuestionInterval(
        id=interval_id, question_original=f"q{interval_id}", answer_refined=answer_refined, start_seconds=30
    )
    record.video = Video(youtube_video_id="vid", title="Live 23", url="https://www.youtube.com/watch?v=vid")
    return RankedInterval(interval=record, rank=interval_id, semantic_score=score, reranker_score=None)


class FakeModel:
    def __init__(self):
        self.calls = []

    def complete(self, messages, *, max_tokens=None, reasoning_effort=None):
        self.calls.append((messages, max_tokens, reasoning_effort))
        return " the answer "


def test_the_top_k_records_and_the_request_settings_reach_the_model(monkeypatch):
    seen = {}

    def fake_retrieve(_db, message, limit, _embedder):
        seen["args"] = (message, limit)
        return [_ranked("a1", 1), _ranked("a2", 2)]

    monkeypatch.setattr(chat, "retrieve_intervals", fake_retrieve)
    model = FakeModel()

    reply = chat.reply_to_message(object(), "msg", object(), model, top_k=5, max_tokens=10000, reasoning_effort="low")

    assert seen["args"] == ("msg", 5)
    assert reply.answer == "the answer" and len(reply.sources) == 2
    messages, max_tokens, effort = model.calls[0]
    assert (max_tokens, effort) == (10000, "low")
    assert "a1" in messages[1].content and "a2" in messages[1].content


def test_nothing_retrieved_still_calls_the_model_with_no_sources(monkeypatch):
    monkeypatch.setattr(chat, "retrieve_intervals", lambda *_a: [])
    model = FakeModel()

    reply = chat.reply_to_message(object(), "msg", object(), model, top_k=5, max_tokens=10000)

    assert reply.answer == "the answer" and reply.sources == [] and len(model.calls) == 1


def test_chat_endpoint_returns_the_answer_with_its_sources(monkeypatch):
    monkeypatch.setattr(chat_router, "get_language_model", lambda: FakeModel())
    monkeypatch.setattr(chat_router, "get_embedder", lambda: object())
    monkeypatch.setattr(
        chat_router,
        "reply_to_message",
        lambda *_a, **kw: (
            seen_history.append(kw["history"]) or chat.ChatReply("answer", [_ranked("a1")])
            if kw["reasoning_effort"] == "medium"
            else None
        ),
    )
    seen_history = []
    turns = {7: [SimpleNamespace(question="q2", answer="a2"), SimpleNamespace(question="q1", answer="a1")]}
    monkeypatch.setattr(
        chat_router.chat_repo, "list_turns_before", lambda _db, sid, before_id, limit: turns.get(sid, [])[:limit]
    )
    session = SimpleNamespace(id=7)
    saved = []
    monkeypatch.setattr(chat_router.chat_repo, "get_session", lambda _db, user_id, sid: session if sid == 7 else None)
    monkeypatch.setattr(chat_router.chat_repo, "add_turn", lambda _db, s, q, a: saved.append((s.id, q, a)))
    monkeypatch.setattr(chat_router.chat_repo, "create_session", lambda _db, user_id: SimpleNamespace(id=9))
    app.dependency_overrides[get_db] = lambda: SimpleNamespace(commit=lambda: None)
    app.dependency_overrides[current_user] = lambda: SimpleNamespace(id=1)
    try:
        client = TestClient(app)
        headers = {}
        body = {"session_id": 7, "message": "hi", "config": {"reasoning_effort": "medium"}}
        response = client.post("/chat", json=body, headers=headers)
        bad = client.post("/chat", json={**body, "config": {"reasoning_effort": "extreme"}}, headers=headers)
        other_session = client.post("/chat", json={**body, "session_id": 8}, headers=headers)
        new_session = client.post("/chat", json={"message": "hello", "config": {"reasoning_effort": "medium"}}, headers=headers)
    finally:
        app.dependency_overrides.clear()

    assert saved == [(7, "hi", "answer"), (9, "hello", "answer")]
    # The session's last turns reach the model oldest first; a new session has none.
    assert seen_history == [[("q1", "a1"), ("q2", "a2")], []]
    assert new_session.json()["session_id"] == 9
    assert other_session.status_code == 404

    assert response.status_code == 200
    assert response.json() == {
        "session_id": 7,
        "answer": "answer",
        "sources": [
            {
                "interval_id": 1,
                "question": "q1",
                "video_title": "Live 23",
                "url": "https://www.youtube.com/watch?v=vid&t=30s",
                "start_seconds": 30,
                "semantic_score": 0.7,
            }
        ],
    }
    assert bad.status_code == 422
