from fastapi.testclient import TestClient

from app import auth as auth_module
from app.main import app


def fake_firebase_user(token):
    return {"uid": "fb123", "email": "jane@example.com", "name": "Jane", "role": "user"}


def test_me_accepts_a_firebase_token(fake_db, monkeypatch):
    monkeypatch.setattr(auth_module, "is_firebase_token", lambda token: True)
    monkeypatch.setattr(auth_module, "verify_firebase_token", fake_firebase_user)
    client = TestClient(app)

    response = client.get("/auth/me", headers={"Authorization": "Bearer firebase-token"})

    assert response.status_code == 200
    assert response.json()["id"] == "fb123"
    assert response.json()["role"] == "user"


def test_bad_firebase_token_is_rejected(fake_db, monkeypatch):
    def broken(token):
        raise ValueError("bad token")

    monkeypatch.setattr(auth_module, "is_firebase_token", lambda token: True)
    monkeypatch.setattr(auth_module, "verify_firebase_token", broken)
    client = TestClient(app)

    response = client.get("/auth/me", headers={"Authorization": "Bearer firebase-token"})

    assert response.status_code == 401