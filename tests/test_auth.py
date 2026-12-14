import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import hash_password, require_admin
from app.database import Base, get_db
from app.main import app
from app.models.booking import Booking
from app.models.event import Event
from app.models.user import User

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

EVENT = {
    "title": "Nairobi Jazz Night",
    "description": "An evening of live jazz",
    "venue": "Alliance Francaise",
    "category": "Music",
    "date": "2026-12-20T19:00:00",
    "price": 1500,
    "total_tickets": 100,
    "image_url": None,
}


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client():
    # Each test gets a fresh database and the real admin check
    saved = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides.pop(require_admin, None)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as test_client:
        yield test_client
    Base.metadata.drop_all(bind=engine)
    app.dependency_overrides.clear()
    app.dependency_overrides.update(saved)


def register(client, email="jane@example.com", password="secret123"):
    return client.post(
        "/auth/register",
        json={"name": "Jane Wanjiku", "email": email, "password": password},
    )


def login(client, email="jane@example.com", password="secret123"):
    return client.post("/auth/login", data={"username": email, "password": password})


def auth_header(token):
    return {"Authorization": f"Bearer {token}"}


def make_admin(email="admin@example.com", password="admin123"):
    db = TestingSession()
    db.add(
        User(
            name="Admin",
            email=email,
            password_hash=hash_password(password),
            auth_provider="email",
            role="admin",
        )
    )
    db.commit()
    db.close()


def test_register_creates_user(client):
    res = register(client)
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == "jane@example.com"
    assert body["role"] == "user"
    assert "password" not in body
    assert "password_hash" not in body


def test_register_duplicate_email(client):
    register(client)
    res = register(client)
    assert res.status_code == 400


def test_login_success(client):
    register(client)
    res = login(client)
    assert res.status_code == 200
    assert res.json()["token_type"] == "bearer"
    assert res.json()["access_token"]


def test_login_wrong_password(client):
    register(client)
    res = login(client, password="wrong-password")
    assert res.status_code == 401


def test_me_with_token(client):
    register(client)
    token = login(client).json()["access_token"]
    res = client.get("/auth/me", headers=auth_header(token))
    assert res.status_code == 200
    assert res.json()["email"] == "jane@example.com"


def test_me_without_token(client):
    res = client.get("/auth/me")
    assert res.status_code == 401


def test_me_with_bad_token(client):
    res = client.get("/auth/me", headers=auth_header("not-a-real-token"))
    assert res.status_code == 401


def test_normal_user_cannot_create_event(client):
    register(client)
    token = login(client).json()["access_token"]
    res = client.post("/events", json=EVENT, headers=auth_header(token))
    assert res.status_code == 403


def test_admin_can_create_event(client):
    make_admin()
    token = login(client, "admin@example.com", "admin123").json()["access_token"]
    res = client.post("/events", json=EVENT, headers=auth_header(token))
    assert res.status_code == 201
    assert res.json()["title"] == "Nairobi Jazz Night"