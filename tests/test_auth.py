from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.api.dependencies import get_db
from backend.api.main import app
from backend.core.config import settings
from backend.data_access.repositories import users as user_repo


def test_every_request_is_the_default_user_and_needs_no_token(monkeypatch):
    monkeypatch.setattr(settings, "auth_default_username", "ohadhoud")
    user = SimpleNamespace(id=7)
    monkeypatch.setattr(user_repo, "get_by_username", lambda _db, name: user if name == "ohadhoud" else None)
    seen = {}

    def fake_list_sessions(_db, user_id, **_k):
        seen["user_id"] = user_id
        return []

    monkeypatch.setattr("backend.api.routers.chat.chat_repo.list_sessions", fake_list_sessions)
    app.dependency_overrides[get_db] = lambda: SimpleNamespace()
    try:
        response = TestClient(app).get("/chat/sessions")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200 and seen["user_id"] == 7
