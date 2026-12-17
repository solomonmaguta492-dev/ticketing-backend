from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from firebase_admin import firestore

from app.auth import get_current_user, require_admin
from app.config import settings
from app.firebase_config import db
from app.mocks.bookings import MOCK_BOOKINGS
from app.schemas import BookingCreate, BookingRead

router = APIRouter()

# Error messages shown on the /docs page
NOT_LOGGED_IN = {401: {"description": "Missing, invalid or expired token"}}
NOT_ADMIN = {403: {"description": "Admin access required"}}
NOT_YOURS = {403: {"description": "The booking belongs to someone else"}}
NO_BOOKING = {404: {"description": "Booking not found"}}


def run_in_transaction(func, *args):
    # Firestore retries func if another write touches the same documents
    transaction = db.transaction()
    return firestore.transactional(func)(transaction, *args)


def has_started(when) -> bool:
    if isinstance(when, str):
        when = datetime.fromisoformat(when)
    # Dates saved without a time zone are treated as UTC
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when <= datetime.now(timezone.utc)


def event_summary(event_id: str, event: dict) -> dict:
    return {
        "id": event_id,
        "title": event.get("title", ""),
        "venue": event.get("venue", ""),
        "date": event.get("date"),
    }


def with_events(bookings: list[dict]) -> list[dict]:
    summaries: dict[str, dict | None] = {}
    for booking in bookings:
        event_id = booking["event_id"]
        if event_id not in summaries:
            doc = db.collection("events").document(event_id).get()
            summaries[event_id] = event_summary(event_id, doc.to_dict()) if doc.exists else None
        booking["event"] = summaries[event_id]
    return bookings


def newest_first(bookings: list[dict]) -> list[dict]:
    return sorted(bookings, key=lambda b: b.get("created_at", ""), reverse=True)


def stream_bookings(query) -> list[dict]:
    return [{"id": doc.id, **doc.to_dict()} for doc in query.stream()]


def book_tickets(transaction, event_ref, booking_ref, user_id: str, quantity: int):
    snapshot = event_ref.get(transaction=transaction)
    if not snapshot.exists:
        raise HTTPException(status_code=404, detail="Event not found")
    event = snapshot.to_dict()
    if has_started(event["date"]):
        raise HTTPException(status_code=400, detail="This event has already taken place")
    if event.get("tickets_left", 0) < quantity:
        raise HTTPException(status_code=400, detail="Not enough tickets left")

    booking = {
        "user_id": user_id,
        "event_id": event_ref.id,
        "quantity": quantity,
        "total_price": str(Decimal(str(event["price"])) * quantity),
        "status": "confirmed",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    transaction.update(event_ref, {"tickets_left": event["tickets_left"] - quantity})
    transaction.set(booking_ref, booking)
    return booking, event


def cancel_tickets(transaction, booking_ref, user_id: str):
    snapshot = booking_ref.get(transaction=transaction)
    if not snapshot.exists:
        raise HTTPException(status_code=404, detail="Booking not found")
    booking = snapshot.to_dict()
    if booking["user_id"] != user_id:
        raise HTTPException(status_code=403, detail="Not allowed to cancel this booking")
    if booking["status"] == "cancelled":
        raise HTTPException(status_code=400, detail="Booking is already cancelled")

    event_ref = db.collection("events").document(booking["event_id"])
    event_snapshot = event_ref.get(transaction=transaction)

    transaction.update(booking_ref, {"status": "cancelled"})
    if event_snapshot.exists:
        tickets_left = event_snapshot.to_dict()["tickets_left"] + booking["quantity"]
        transaction.update(event_ref, {"tickets_left": tickets_left})
    return {**booking, "status": "cancelled"}


@router.post(
    "",
    response_model=BookingRead,
    status_code=status.HTTP_201_CREATED,
    summary="Book tickets",
    description=(
        "Books 1 to 10 tickets for an event as the logged-in user. "
        "`total_price` is the event price times `quantity`. Tickets are checked "
        "and taken in one Firestore transaction, so two people can never buy "
        "the same last ticket."
    ),
    responses={
        **NOT_LOGGED_IN,
        400: {"description": "The event has already started, or not enough tickets are left"},
        404: {"description": "Event not found"},
        422: {"description": "Quantity is not between 1 and 10"},
    },
)
def create_booking(
    payload: BookingCreate,
    current_user: dict = Depends(get_current_user),
):
    event_ref = db.collection("events").document(payload.event_id)
    booking_ref = db.collection("bookings").document()
    booking, event = run_in_transaction(
        book_tickets, event_ref, booking_ref, current_user["id"], payload.quantity
    )
    return {
        "id": booking_ref.id,
        **booking,
        "event": event_summary(event_ref.id, event),
    }


@router.get(
    "/me",
    response_model=list[BookingRead],
    summary="List my bookings",
    description=(
        "Returns the logged-in user's bookings, newest first, each with the "
        "event's title, venue and date. In mock mode, returns sample bookings."
    ),
    responses={**NOT_LOGGED_IN},
)
def list_my_bookings(current_user: dict = Depends(get_current_user)):
    if settings.MOCK_MODE:
        return [{**b, "user_id": current_user["id"]} for b in MOCK_BOOKINGS]

    query = db.collection("bookings").where("user_id", "==", current_user["id"])
    return with_events(newest_first(stream_bookings(query)))


@router.get(
    "",
    response_model=list[BookingRead],
    summary="List all bookings (admin)",
    description=(
        "Admin only. Returns every booking, newest first. Pass `event_id` to "
        "see the bookings for one event."
    ),
    responses={**NOT_LOGGED_IN, **NOT_ADMIN},
)
def list_all_bookings(
    event_id: str | None = None,
    admin: dict = Depends(require_admin),
):
    query = db.collection("bookings")
    if event_id is not None:
        query = query.where("event_id", "==", event_id)
    return with_events(newest_first(stream_bookings(query)))


@router.get(
    "/{booking_id}",
    response_model=BookingRead,
    summary="Get a booking",
    description=(
        "Returns one booking with its event. Users can only view their own "
        "bookings; admins can view any booking."
    ),
    responses={**NOT_LOGGED_IN, **NOT_YOURS, **NO_BOOKING},
)
def get_booking(
    booking_id: str,
    current_user: dict = Depends(get_current_user),
):
    doc = db.collection("bookings").document(booking_id).get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Booking not found")
    booking = {"id": doc.id, **doc.to_dict()}
    if booking["user_id"] != current_user["id"] and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Not allowed to view this booking")
    return with_events([booking])[0]


@router.post(
    "/{booking_id}/cancel",
    response_model=BookingRead,
    summary="Cancel a booking",
    description=(
        "Cancels one of the logged-in user's bookings and gives its tickets "
        "back to the event. A booking can only be cancelled once."
    ),
    responses={
        **NOT_LOGGED_IN,
        **NOT_YOURS,
        **NO_BOOKING,
        400: {"description": "The booking is already cancelled"},
    },
)
def cancel_booking(
    booking_id: str,
    current_user: dict = Depends(get_current_user),
):
    booking_ref = db.collection("bookings").document(booking_id)
    booking = run_in_transaction(cancel_tickets, booking_ref, current_user["id"])
    return with_events([{"id": booking_id, **booking}])[0]