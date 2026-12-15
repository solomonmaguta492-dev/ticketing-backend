from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_current_user
from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.mocks.bookings import MOCK_BOOKINGS
from app.models import Event, User

# In-memory SQLite, kept separate from tiketihub.db
engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def users(db_session):
    alice = User(name="Alice", email="alice@test.com", auth_provider="email")
    bob = User(name="Bob", email="bob@test.com", auth_provider="email")
    admin = User(
        name="Admin", email="admin@test.com", auth_provider="email", role="admin"
    )
    db_session.add_all([alice, bob, admin])
    db_session.commit()
    return {"alice": alice.id, "bob": bob.id, "admin": admin.id}


@pytest.fixture
def logged_in(users):
    # Tests switch user by setting logged_in["user_id"]
    return {"user_id": users["alice"]}


@pytest.fixture
def client(db_session, logged_in, monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", False)

    def override_get_db():
        yield db_session

    def fake_current_user(db: Session = Depends(get_db)) -> User:
        # A real user row in the test database stands in for a logged-in user
        return db.get(User, logged_in["user_id"])

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = fake_current_user
    yield TestClient(app)
    app.dependency_overrides.clear()


def make_event(db_session, users, *, tickets=10, days_from_now=30, price="1500.00"):
    event = Event(
        title="Jazz Night",
        description="Live jazz in the city.",
        venue="KICC",
        category="Music",
        date=datetime.now(timezone.utc) + timedelta(days=days_from_now),
        price=Decimal(price),
        total_tickets=tickets,
        tickets_left=tickets,
        created_by=users["admin"],
    )
    db_session.add(event)
    db_session.commit()
    return event.id


def tickets_left(db_session, event_id):
    db_session.expire_all()
    return db_session.get(Event, event_id).tickets_left


def book(client, event_id, quantity=1):
    return client.post("/bookings", json={"event_id": event_id, "quantity": quantity})


def test_create_booking_reduces_tickets_left(client, db_session, users):
    event_id = make_event(db_session, users, tickets=10, price="1500.00")

    response = book(client, event_id, quantity=3)

    assert response.status_code == 201
    data = response.json()
    assert data["user_id"] == users["alice"]
    assert data["quantity"] == 3
    assert Decimal(data["total_price"]) == Decimal("4500.00")
    assert data["status"] == "confirmed"
    assert data["event"]["title"] == "Jazz Night"
    assert data["event"]["venue"] == "KICC"
    assert "date" in data["event"]
    assert tickets_left(db_session, event_id) == 7


def test_create_booking_not_enough_tickets(client, db_session, users):
    event_id = make_event(db_session, users, tickets=2)

    response = book(client, event_id, quantity=3)

    assert response.status_code == 400
    assert response.json() == {"detail": "Not enough tickets left"}
    assert tickets_left(db_session, event_id) == 2


def test_create_booking_sold_out_after_last_tickets(client, db_session, users):
    event_id = make_event(db_session, users, tickets=2)

    assert book(client, event_id, quantity=2).status_code == 201
    assert book(client, event_id, quantity=1).status_code == 400
    assert tickets_left(db_session, event_id) == 0


def test_create_booking_past_event(client, db_session, users):
    event_id = make_event(db_session, users, days_from_now=-1)

    response = book(client, event_id)

    assert response.status_code == 400
    assert tickets_left(db_session, event_id) == 10


@pytest.mark.parametrize("quantity", [0, 11])
def test_create_booking_invalid_quantity(client, db_session, users, quantity):
    event_id = make_event(db_session, users)

    response = book(client, event_id, quantity=quantity)

    assert response.status_code == 422


def test_create_booking_event_not_found(client):
    response = book(client, 999)

    assert response.status_code == 404


def test_my_bookings_only_shows_own_newest_first(client, db_session, users, logged_in):
    event_id = make_event(db_session, users)
    first = book(client, event_id, quantity=1).json()
    second = book(client, event_id, quantity=2).json()
    logged_in["user_id"] = users["bob"]
    book(client, event_id, quantity=1)
    logged_in["user_id"] = users["alice"]

    response = client.get("/bookings/me")

    assert response.status_code == 200
    ids = [b["id"] for b in response.json()]
    assert ids == [second["id"], first["id"]]


def test_get_own_booking(client, db_session, users):
    event_id = make_event(db_session, users)
    booking = book(client, event_id).json()

    response = client.get(f"/bookings/{booking['id']}")

    assert response.status_code == 200
    assert response.json() == booking


def test_get_someone_elses_booking_forbidden(client, db_session, users, logged_in):
    event_id = make_event(db_session, users)
    booking = book(client, event_id).json()
    logged_in["user_id"] = users["bob"]

    response = client.get(f"/bookings/{booking['id']}")

    assert response.status_code == 403


def test_admin_can_get_any_booking(client, db_session, users, logged_in):
    event_id = make_event(db_session, users)
    booking = book(client, event_id).json()
    logged_in["user_id"] = users["admin"]

    response = client.get(f"/bookings/{booking['id']}")

    assert response.status_code == 200


def test_get_booking_not_found(client):
    response = client.get("/bookings/999")

    assert response.status_code == 404


def test_cancel_booking_returns_tickets(client, db_session, users):
    event_id = make_event(db_session, users, tickets=10)
    booking = book(client, event_id, quantity=4).json()
    assert tickets_left(db_session, event_id) == 6

    response = client.post(f"/bookings/{booking['id']}/cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert tickets_left(db_session, event_id) == 10


def test_cancel_booking_twice_rejected(client, db_session, users):
    event_id = make_event(db_session, users, tickets=10)
    booking = book(client, event_id, quantity=4).json()
    client.post(f"/bookings/{booking['id']}/cancel")

    response = client.post(f"/bookings/{booking['id']}/cancel")

    assert response.status_code == 400
    assert tickets_left(db_session, event_id) == 10


def test_cancel_someone_elses_booking_forbidden(client, db_session, users, logged_in):
    event_id = make_event(db_session, users)
    booking = book(client, event_id).json()
    logged_in["user_id"] = users["bob"]

    response = client.post(f"/bookings/{booking['id']}/cancel")

    assert response.status_code == 403


def test_admin_list_all_bookings(client, db_session, users, logged_in):
    event_a = make_event(db_session, users)
    event_b = make_event(db_session, users)
    book(client, event_a)
    logged_in["user_id"] = users["bob"]
    book(client, event_b)
    logged_in["user_id"] = users["admin"]

    all_bookings = client.get("/bookings")
    filtered = client.get("/bookings", params={"event_id": event_a})

    assert all_bookings.status_code == 200
    assert len(all_bookings.json()) == 2
    assert [b["event_id"] for b in filtered.json()] == [event_a]


def test_admin_list_forbidden_for_normal_user(client):
    response = client.get("/bookings")

    assert response.status_code == 403


def test_mock_mode_my_bookings(client, users, monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", True)

    response = client.get("/bookings/me")

    assert response.status_code == 200
    data = response.json()
    assert len(data) == len(MOCK_BOOKINGS) == 3
    assert all(b["user_id"] == users["alice"] for b in data)
