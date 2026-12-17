from datetime import datetime, timedelta, timezone

from app.mocks.events import MOCK_EVENTS

EAT = timezone(timedelta(hours=3))
EVENTS_BY_ID = {event["id"]: event for event in MOCK_EVENTS}


def mock_booking(
    booking_id: str,
    event_id: str,
    quantity: int,
    status: str,
    created_at: datetime,
) -> dict:
    event = EVENTS_BY_ID[event_id]
    return {
        "id": booking_id,
        "user_id": "1",
        "event_id": event_id,
        "quantity": quantity,
        "total_price": event["price"] * quantity,
        "status": status,
        "created_at": created_at,
        "event": {
            "id": event["id"],
            "title": event["title"],
            "venue": event["venue"],
            "date": event["date"],
        },
    }


# Newest first, matching GET /bookings/me
MOCK_BOOKINGS: list[dict] = [
    mock_booking("3", "5", 2, "confirmed", datetime(2026, 12, 12, 20, 15, tzinfo=EAT)),
    mock_booking("2", "3", 4, "cancelled", datetime(2026, 12, 8, 13, 40, tzinfo=EAT)),
    mock_booking("1", "1", 2, "confirmed", datetime(2026, 12, 3, 10, 5, tzinfo=EAT)),
]
