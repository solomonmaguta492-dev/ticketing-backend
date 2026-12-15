from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.auth import get_current_user, require_admin
from app.config import settings
from app.database import get_db
from app.mocks.bookings import MOCK_BOOKINGS
from app.models import Booking, Event, User
from app.schemas import BookingCreate, BookingRead

router = APIRouter()

NEWEST_FIRST = (Booking.created_at.desc(), Booking.id.desc())


def has_started(when: datetime) -> bool:
    # SQLite returns naive datetimes, so treat those as UTC
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when <= datetime.now(timezone.utc)


def get_booking_or_404(db: Session, booking_id: int) -> Booking:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    return booking


@router.post(
    "",
    response_model=BookingRead,
    status_code=status.HTTP_201_CREATED,
    summary="Book tickets",
    description=(
        "Books 1 to 10 tickets for an event as the logged-in user. "
        "`total_price` is the event price times `quantity`. Returns 404 if "
        "the event does not exist, 400 if it has already started or there "
        "are not enough tickets left, and 422 for an invalid quantity."
    ),
)
def create_booking(
    payload: BookingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    event = db.get(Event, payload.event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    if has_started(event.date):
        raise HTTPException(status_code=400, detail="This event has already taken place")

    # Single conditional UPDATE so concurrent bookings can never oversell
    result = db.execute(
        update(Event)
        .where(Event.id == event.id, Event.tickets_left >= payload.quantity)
        .values(tickets_left=Event.tickets_left - payload.quantity)
    )
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(status_code=400, detail="Not enough tickets left")

    booking = Booking(
        user_id=current_user.id,
        event_id=event.id,
        quantity=payload.quantity,
        total_price=event.price * payload.quantity,
        status="confirmed",
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)
    return booking


@router.get(
    "/me",
    response_model=list[BookingRead],
    summary="List my bookings",
    description=(
        "Returns the logged-in user's bookings, newest first, each with the "
        "event's title, venue and date. In mock mode, returns sample bookings."
    ),
)
def list_my_bookings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if settings.MOCK_MODE:
        return [{**b, "user_id": current_user.id} for b in MOCK_BOOKINGS]

    query = (
        select(Booking)
        .where(Booking.user_id == current_user.id)
        .options(selectinload(Booking.event))
        .order_by(*NEWEST_FIRST)
    )
    return db.scalars(query).all()


@router.get(
    "",
    response_model=list[BookingRead],
    summary="List all bookings (admin)",
    description=(
        "Admin only. Returns every booking, newest first. Pass `event_id` to "
        "see the bookings for one event. Returns 403 for non-admin users."
    ),
)
def list_all_bookings(
    event_id: int | None = None,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    query = select(Booking).options(selectinload(Booking.event))
    if event_id is not None:
        query = query.where(Booking.event_id == event_id)
    return db.scalars(query.order_by(*NEWEST_FIRST)).all()


@router.get(
    "/{booking_id}",
    response_model=BookingRead,
    summary="Get a booking",
    description=(
        "Returns one booking. Users can only view their own bookings and get "
        "403 for anyone else's; admins can view any booking. Returns 404 if "
        "the booking does not exist."
    ),
)
def get_booking(
    booking_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    booking = get_booking_or_404(db, booking_id)
    if booking.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not allowed to view this booking")
    return booking


@router.post(
    "/{booking_id}/cancel",
    response_model=BookingRead,
    summary="Cancel a booking",
    description=(
        "Cancels one of the logged-in user's bookings and returns its tickets "
        "to the event. Returns 403 if the booking belongs to someone else, "
        "400 if it is already cancelled, and 404 if it does not exist."
    ),
)
def cancel_booking(
    booking_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    booking = get_booking_or_404(db, booking_id)
    if booking.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not allowed to cancel this booking")

    # Conditional UPDATE so a double cancel can never return tickets twice
    result = db.execute(
        update(Booking)
        .where(Booking.id == booking.id, Booking.status == "confirmed")
        .values(status="cancelled")
    )
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(status_code=400, detail="Booking is already cancelled")

    db.execute(
        update(Event)
        .where(Event.id == booking.event_id)
        .values(tickets_left=Event.tickets_left + booking.quantity)
    )
    db.commit()
    db.refresh(booking)
    return booking
