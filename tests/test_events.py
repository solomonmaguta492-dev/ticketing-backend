from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.auth import require_admin
from app.config import settings
from app.main import app
from app.mocks.events import MOCK_EVENTS

ADMIN_EMAIL = "admin@test.com"


@pytest.fixture
def client(fake_db, monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", False)

    def fake_admin():
        docs = list(fake_db.collection("users").where("email", "==", ADMIN_EMAIL).limit(1).stream())
        if not docs:
            _, ref = fake_db.collection("users").add(
                {"name": "Test Admin", "email": ADMIN_EMAIL, "auth_provider": "email", "role": "admin"}
            )
            doc = ref.get()
        else:
            doc = docs[0]
        return {"id": doc.id, **doc.to_dict()}

    app.dependency_overrides[require_admin] = fake_admin
    yield TestClient(app)
    app.dependency_overrides.clear()


def event_payload(**overrides):
    payload = {
        "title": "Jazz Night",
        "description": "Live jazz in the city.",
        "venue": "KICC",
        "category": "Music",
        "date": "2027-03-15T19:00:00",
        "price": "1500.00",
        "total_tickets": 100,
        "image_url": None,
    }
    payload.update(overrides)
    return payload


def create_event(client, **overrides):
    response = client.post("/events", json=event_payload(**overrides))
    assert response.status_code == 201
    return response.json()


def test_list_events_empty(client):
    response = client.get("/events")

    assert response.status_code == 200
    assert response.json() == []


def test_create_event_sets_tickets_left_and_admin_creator(client, fake_db):
    data = create_event(client)

    assert data["title"] == "Jazz Night"
    assert data["total_tickets"] == 100
    assert data["tickets_left"] == 100
    assert Decimal(data["price"]) == Decimal("1500.00")

    admin = fake_db.collection("users").document(data["created_by"]).get()
    assert admin.exists
    assert admin.to_dict()["role"] == "admin"


def test_create_event_creator_is_logged_in_admin(client, fake_db):
    _, user_ref = fake_db.collection("users").add(
        {"name": "Jane", "email": "jane@wxample.com", "auth_provider": "email", "role": "user"}
    )
    data = create_event(client)

    admins = list(fake_db.collection("users").where("email", "==", ADMIN_EMAIL).limit(1).stream())
    assert len(admins) == 1
    admin = admins[0]
    assert data["created_by"] == admin.id
    assert data["created_by"] != user_ref.id


def test_create_event_invalid_payload(client):
    response = client.post("/events", json=event_payload(total_tickets=0))

    assert response.status_code == 422


def test_list_events_ordered_by_date(client):
    create_event(client, title="Later", date="2027-05-01T10:00:00")
    create_event(client, title="Sooner", date="2027-01-01T10:00:00")

    titles = [e["title"] for e in client.get("/events").json()]

    assert titles == ["Sooner", "Later"]


def test_list_events_filter_by_category(client):
    create_event(client, title="Concert", category="Music")
    create_event(client, title="Match", category="Sports")

    response = client.get("/events", params={"category": "sports"})

    assert [e["title"] for e in response.json()] == ["Match"]


def test_list_events_search_title_and_venue(client):
    create_event(client, title="Jazz Night", venue="KICC")
    create_event(client, title="Rugby Sevens", venue="Kasarani Stadium")
    create_event(client, title="Food Fest", venue="Carnivore")

    by_title = client.get("/events", params={"search": "jazz"}).json()
    by_venue = client.get("/events", params={"search": "kasarani"}).json()

    assert [e["title"] for e in by_title] == ["Jazz Night"]
    assert [e["title"] for e in by_venue] == ["Rugby Sevens"]


def test_get_event(client):
    created = create_event(client)

    response = client.get(f"/events/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_get_event_not_found(client):
    response = client.get("/events/999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Event not found"}


def test_update_event(client):
    created = create_event(client)

    response = client.put(
        f"/events/{created['id']}", json={"title": "Updated", "price": "2000.00"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Updated"
    assert Decimal(data["price"]) == Decimal("2000.00")
    assert data["venue"] == created["venue"]


def test_update_total_tickets_keeps_sold_count(client, fake_db):
    created = create_event(client, total_tickets=100)
    fake_db.collection("events").document(created["id"]).update({"tickets_left": 70})

    response = client.put(f"/events/{created['id']}", json={"total_tickets": 150})

    assert response.status_code == 200
    assert response.json()["tickets_left"] == 120


def test_update_total_tickets_below_sold_rejected(client, fake_db):
    created = create_event(client, total_tickets=100)
    fake_db.collection("events").document(created["id"]).update({"tickets_left": 40})

    response = client.put(f"/events/{created['id']}", json={"total_tickets": 50})

    assert response.status_code == 400

def test_update_event_rejects_null_required_field(client):
    created = create_event(client)

    response = client.put(f"/events/{created['id']}", json={"title": None})

    assert response.status_code == 422


def test_update_event_not_found(client):
    response = client.put("/events/999", json={"title": "Nope"})

    assert response.status_code == 404


def test_delete_event(client):
    created = create_event(client)

    response = client.delete(f"/events/{created['id']}")

    assert response.status_code == 204
    assert client.get(f"/events/{created['id']}").status_code == 404


def test_delete_event_with_bookings_rejected(client, fake_db):
    created = create_event(client)
    fake_db.collection("bookings").add(
        {
            "user_id": created["created_by"],
            "event_id": created["id"],
            "quantity": 2,
            "total_price": "3000.00",
        }
    )

    response = client.delete(f"/events/{created['id']}")

    assert response.status_code == 409


def test_delete_event_not_found(client):
    response = client.delete("/events/999")

    assert response.status_code == 404


def test_mock_mode_list_events(client, monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", True)

    data = client.get("/events").json()

    assert len(data) == len(MOCK_EVENTS) == 6
    dates = [e["date"] for e in data]
    assert dates == sorted(dates)


def test_mock_mode_get_event(client, monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", True)

    response = client.get("/events/1")

    assert response.status_code == 200
    assert response.json()["title"] == MOCK_EVENTS[0]["title"]


def test_mock_mode_get_event_not_found(client, monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", True)

    response = client.get("/events/999")

    assert response.status_code == 404