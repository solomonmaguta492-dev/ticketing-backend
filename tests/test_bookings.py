from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.auth import get_current_user, require_admin
from app.config import settings
from app.main import app
from app.mocks.bookings import MOCK_BOOKINGS
from app.routers import bookings as bookings_router

ALICE = {"id": "alice-id", "name": "Alice", "email": "alice@test.com", "auth_provider": "email", "role": "user"}
BOB = {"id": "bob-id", "name": "Bob", "email": "bob@test.com", "auth_provider": "email", "role": "user"}
ADMIN = {"id": "admin-id", "name": "Admin", "email": "admin@test.com", "auth_provider": "email", "role": "admin"}


@pytest.fixture
def logged_in():
    # Tests switch user by setting logged_in["user"]
    return {"user": ALICE}


@pytest.fixture
def client(fake_db, logged_in, monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", False)

    def fake_current_user():
        return dict(logged_in["user"])

    def fake_admin():
        # Runs the real role check against the fake user
        return require_admin(fake_current_user())

    app.dependency_overrides[get_current_user] = fake_current_user
    app.dependency_overrides[require_admin] = fake_admin
    yield TestClient(app)
    app.dependency_overrides.clear()


def make_event(fake_db, *, tickets=10, days_from_now=30, price="1500.00"):
    _, ref = fake_db.collection("events").add(
        {
            "title": "Jazz Night",
            "description": "Live jazz in the city.",
            "venue": "KICC",
            "category": "Music",
            "date": (datetime.now(timezone.utc) + timedelta(days=days_from_now)).isoformat(),
            "price": price,
            "total_tickets": tickets,
            "tickets_left": tickets,
            "image_url": None,
            "created_by": ADMIN["id"],
        }
    )
    return ref.id


def tickets_left(fake_db, event_id):
    return fake_db.collection("events").document(event_id).get().to_dict()["tickets_left"]


def stored_bookings(fake_db):
    return list(fake_db.collection("bookings").stream())


def book(client, event_id, quantity=1):
    return client.post("/bookings", json={"event_id": event_id, "quantity": quantity})


def test_create_booking_reduces_tickets_left(client, fake_db):
    event_id = make_event(fake_db, tickets=10, price="1500.00")

    response = book(client, event_id, quantity=3)

    assert response.status_code == 201
    data = response.json()
    assert data["user_id"] == ALICE["id"]
    assert data["event_id"] == event_id
    assert data["quantity"] == 3
    assert Decimal(data["total_price"]) == Decimal("4500.00")
    assert data["status"] == "confirmed"
    assert data["created_at"]
    assert data["event"]["id"] == event_id
    assert data["event"]["title"] == "Jazz Night"
    assert data["event"]["venue"] == "KICC"
    assert data["event"]["date"]
    assert tickets_left(fake_db, event_id) == 7

    saved = fake_db.collection("bookings").document(data["id"]).get()
    assert saved.exists
    assert saved.to_dict()["status"] == "confirmed"
    assert saved.to_dict()["created_at"]


def test_booking_and_cancel_run_in_a_transaction(client, fake_db, monkeypatch):
    calls = []
    real_helper = bookings_router.run_in_transaction

    def spy(func, *args):
        calls.append(func.__name__)
        return real_helper(func, *args)

    monkeypatch.setattr(bookings_router, "run_in_transaction", spy)
    event_id = make_event(fake_db)

    booking = book(client, event_id, quantity=2).json()
    client.post(f"/bookings/{booking['id']}/cancel")

    assert calls == ["book_tickets", "cancel_tickets"]


def test_create_booking_not_enough_tickets(client, fake_db):
    event_id = make_event(fake_db, tickets=2)

    response = book(client, event_id, quantity=3)

    assert response.status_code == 400
    assert response.json() == {"detail": "Not enough tickets left"}
    assert tickets_left(fake_db, event_id) == 2
    assert stored_bookings(fake_db) == []


def test_cannot_overbook_across_bookings(client, fake_db, logged_in):
    event_id = make_event(fake_db, tickets=5)

    assert book(client, event_id, quantity=3).status_code == 201
    logged_in["user"] = BOB
    overbook = book(client, event_id, quantity=3)
    last_tickets = book(client, event_id, quantity=2)
    sold_out = book(client, event_id, quantity=1)

    assert overbook.status_code == 400
    assert overbook.json() == {"detail": "Not enough tickets left"}
    assert last_tickets.status_code == 201
    assert sold_out.status_code == 400
    assert tickets_left(fake_db, event_id) == 0
    assert len(stored_bookings(fake_db)) == 2


def test_create_booking_past_event(client, fake_db):
    event_id = make_event(fake_db, days_from_now=-1)

    response = book(client, event_id)

    assert response.status_code == 400
    assert response.json() == {"detail": "This event has already taken place"}
    assert tickets_left(fake_db, event_id) == 10


@pytest.mark.parametrize("quantity", [0, 11])
def test_create_booking_invalid_quantity(client, fake_db, quantity):
    event_id = make_event(fake_db)

    response = book(client, event_id, quantity=quantity)

    assert response.status_code == 422
    assert tickets_left(fake_db, event_id) == 10


def test_create_booking_event_not_found(client):
    response = book(client, "missing-event")

    assert response.status_code == 404
    assert response.json() == {"detail": "Event not found"}


def test_my_bookings_only_shows_own_newest_first(client, fake_db, logged_in):
    event_id = make_event(fake_db)
    first = book(client, event_id, quantity=1).json()
    second = book(client, event_id, quantity=2).json()
    # Make the order explicit, since two bookings can share a timestamp
    fake_db.collection("bookings").document(first["id"]).update(
        {"created_at": "2026-01-01T00:00:00+00:00"}
    )
    logged_in["user"] = BOB
    book(client, event_id, quantity=1)
    logged_in["user"] = ALICE

    response = client.get("/bookings/me")

    assert response.status_code == 200
    data = response.json()
    assert [b["id"] for b in data] == [second["id"], first["id"]]
    assert all(b["user_id"] == ALICE["id"] for b in data)
    assert all(b["event"]["title"] == "Jazz Night" for b in data)


def test_get_own_booking(client, fake_db):
    event_id = make_event(fake_db)
    booking = book(client, event_id).json()

    response = client.get(f"/bookings/{booking['id']}")

    assert response.status_code == 200
    assert response.json() == booking


def test_get_someone_elses_booking_forbidden(client, fake_db, logged_in):
    event_id = make_event(fake_db)
    booking = book(client, event_id).json()
    logged_in["user"] = BOB

    response = client.get(f"/bookings/{booking['id']}")

    assert response.status_code == 403
    assert response.json() == {"detail": "Not allowed to view this booking"}


def test_admin_can_get_any_booking(client, fake_db, logged_in):
    event_id = make_event(fake_db)
    booking = book(client, event_id).json()
    logged_in["user"] = ADMIN

    response = client.get(f"/bookings/{booking['id']}")

    assert response.status_code == 200
    assert response.json()["id"] == booking["id"]


def test_get_booking_not_found(client):
    response = client.get("/bookings/missing-booking")

    assert response.status_code == 404
    assert response.json() == {"detail": "Booking not found"}


def test_cancel_booking_returns_tickets(client, fake_db):
    event_id = make_event(fake_db, tickets=10)
    booking = book(client, event_id, quantity=4).json()
    assert tickets_left(fake_db, event_id) == 6

    response = client.post(f"/bookings/{booking['id']}/cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert response.json()["event"]["title"] == "Jazz Night"
    assert tickets_left(fake_db, event_id) == 10
    saved = fake_db.collection("bookings").document(booking["id"]).get()
    assert saved.to_dict()["status"] == "cancelled"


def test_cancel_booking_twice_rejected(client, fake_db):
    event_id = make_event(fake_db, tickets=10)
    booking = book(client, event_id, quantity=4).json()
    client.post(f"/bookings/{booking['id']}/cancel")

    response = client.post(f"/bookings/{booking['id']}/cancel")

    assert response.status_code == 400
    assert response.json() == {"detail": "Booking is already cancelled"}
    assert tickets_left(fake_db, event_id) == 10


def test_cancel_someone_elses_booking_forbidden(client, fake_db, logged_in):
    event_id = make_event(fake_db, tickets=10)
    booking = book(client, event_id, quantity=2).json()
    logged_in["user"] = BOB

    response = client.post(f"/bookings/{booking['id']}/cancel")

    assert response.status_code == 403
    assert response.json() == {"detail": "Not allowed to cancel this booking"}
    assert tickets_left(fake_db, event_id) == 8


def test_cancel_booking_not_found(client):
    response = client.post("/bookings/missing-booking/cancel")

    assert response.status_code == 404


def test_admin_list_all_bookings(client, fake_db, logged_in):
    event_a = make_event(fake_db)
    event_b = make_event(fake_db)
    book(client, event_a)
    logged_in["user"] = BOB
    book(client, event_b)
    logged_in["user"] = ADMIN

    all_bookings = client.get("/bookings")
    filtered = client.get("/bookings", params={"event_id": event_a})

    assert all_bookings.status_code == 200
    assert len(all_bookings.json()) == 2
    assert filtered.status_code == 200
    assert [b["event_id"] for b in filtered.json()] == [event_a]


def test_admin_list_forbidden_for_normal_user(client):
    response = client.get("/bookings")

    assert response.status_code == 403
    assert response.json() == {"detail": "Admin access required"}


def test_mock_mode_my_bookings(client, monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", True)

    response = client.get("/bookings/me")

    assert response.status_code == 200
    data = response.json()
    assert len(data) == len(MOCK_BOOKINGS) == 3
    assert all(b["user_id"] == ALICE["id"] for b in data)
