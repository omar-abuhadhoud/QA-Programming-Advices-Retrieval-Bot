from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.api.dependencies import get_db
from backend.api.main import app
from backend.api.routers import auth
from backend.core.security import hash_password, hash_token
from backend.data_access.repositories import users as user_repo


def test_login_gives_a_new_token_each_time_and_the_token_signs_requests_in(monkeypatch):
    user = SimpleNamespace(id=1, first_name="Omar", last_name="H", hashed_password=hash_password("koko1234"))
    tokens = {}
    monkeypatch.setattr(auth.user_repo, "get_by_username", lambda _db, name: user if name == "ohadhoud" else None)
    monkeypatch.setattr(auth.user_repo, "add_token", lambda _db, u, token_hash: tokens.__setitem__(token_hash, u))
    monkeypatch.setattr(user_repo, "get_by_token_hash", lambda _db, token_hash: tokens.get(token_hash))
    app.dependency_overrides[get_db] = lambda: SimpleNamespace(commit=lambda: None)
    try:
        client = TestClient(app)
        first = client.post("/auth/login", json={"username": "ohadhoud", "password": "koko1234"})
        second = client.post("/auth/login", json={"username": "ohadhoud", "password": "koko1234"})
        wrong = client.post("/auth/login", json={"username": "ohadhoud", "password": "nope"})
        unknown = client.post("/auth/login", json={"username": "someone", "password": "koko1234"})
        monkeypatch.setattr("backend.api.routers.chat.chat_repo.list_sessions", lambda *_a, **_k: [])
        signed_in = client.get("/chat/sessions", headers={"Authorization": f"Bearer {first.json()['token']}"})
        bad_token = client.get("/chat/sessions", headers={"Authorization": "Bearer not-a-token"})
        no_token = client.get("/chat/sessions")
    finally:
        app.dependency_overrides.clear()

    assert first.status_code == 200 and first.json()["user_id"] == 1
    assert first.json()["token"] != second.json()["token"] and len(tokens) == 2  # both stay valid
    assert hash_token(first.json()["token"]) in tokens and first.json()["token"] not in tokens
    assert wrong.status_code == unknown.status_code == 401 and wrong.json() == unknown.json()
    assert signed_in.status_code == 200
    assert bad_token.status_code == no_token.status_code == 401
