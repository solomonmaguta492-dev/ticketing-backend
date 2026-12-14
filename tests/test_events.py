from decimal import Decimal

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import require_admin
from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.mocks.events import MOCK_EVENTS
from app.models import Booking, Event, User

# In-memory SQLite, kept separate from tiketihub.db
engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

ADMIN_EMAIL = "admin@test.com"


def fake_admin(db: Session = Depends(get_db)) -> User:
    # A real admin row in the test database stands in for a logged-in admin
    admin = db.query(User).filter(User.email == ADMIN_EMAIL).first()
    if admin is None:
        admin = User(
            name="Test Admin",
            email=ADMIN_EMAIL,
            auth_provider="email",
            role="admin",
        )
        db.add(admin)
        db.commit()
        db.refresh(admin)
    return admin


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
def client(db_session, monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", False)

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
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


def test_create_event_sets_tickets_left_and_admin_creator(client, db_session):
    data = create_event(client)

    assert data["title"] == "Jazz Night"
    assert data["total_tickets"] == 100
    assert data["tickets_left"] == 100
    assert Decimal(data["price"]) == Decimal("1500.00")

    admin = db_session.get(User, data["created_by"])
    assert admin is not None
    assert admin.role == "admin"


def test_create_event_creator_is_logged_in_admin(client, db_session):
    user = User(name="Jane", email="jane@example.com", auth_provider="email")
    db_session.add(user)
    db_session.commit()

    data = create_event(client)

    admin = db_session.query(User).filter(User.email == ADMIN_EMAIL).first()
    assert data["created_by"] == admin.id
    assert data["created_by"] != user.id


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


def test_update_total_tickets_keeps_sold_count(client, db_session):
    created = create_event(client, total_tickets=100)
    event = db_session.get(Event, created["id"])
    event.tickets_left = 70
    db_session.commit()

    response = client.put(f"/events/{created['id']}", json={"total_tickets": 150})

    assert response.status_code == 200
    assert response.json()["tickets_left"] == 120


def test_update_total_tickets_below_sold_rejected(client, db_session):
    created = create_event(client, total_tickets=100)
    event = db_session.get(Event, created["id"])
    event.tickets_left = 40
    db_session.commit()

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


def test_delete_event_with_bookings_rejected(client, db_session):
    created = create_event(client)
    db_session.add(
        Booking(
            user_id=created["created_by"],
            event_id=created["id"],
            quantity=2,
            total_price=Decimal("3000.00"),
        )
    )
    db_session.commit()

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