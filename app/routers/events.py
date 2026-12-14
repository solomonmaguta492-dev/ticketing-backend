from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.mocks.events import MOCK_EVENTS
from app.models import Event, User
from app.schemas import EventCreate, EventRead, EventUpdate

router = APIRouter()


def get_event_or_404(db: Session, event_id: int) -> Event:
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


def get_default_creator(db: Session) -> User:
    user = db.scalars(select(User).order_by(User.id).limit(1)).first()
    if user is None:
        user = User(
            name="TiketiHub Admin",
            email="admin@example.com",
            auth_provider="email",
            role="admin",
        )
        db.add(user)
        db.flush()
    return user


def filter_mock_events(category: str | None, search: str | None) -> list[dict]:
    events = MOCK_EVENTS
    if category:
        events = [e for e in events if e["category"].lower() == category.lower()]
    if search:
        term = search.lower()
        events = [
            e
            for e in events
            if term in e["title"].lower() or term in e["venue"].lower()
        ]
    return sorted(events, key=lambda e: e["date"])


@router.get(
    "",
    response_model=list[EventRead],
    summary="List events",
    description=(
        "Returns all events ordered by date, soonest first. Filter by an exact "
        "`category` (case-insensitive) and/or a `search` term matched against "
        "the title or venue. In mock mode, returns sample Nairobi events."
    ),
)
def list_events(
    category: str | None = None,
    search: str | None = None,
    db: Session = Depends(get_db),
):
    if settings.MOCK_MODE:
        return filter_mock_events(category, search)

    query = select(Event)
    if category:
        query = query.where(func.lower(Event.category) == category.lower())
    if search:
        pattern = f"%{search}%"
        query = query.where(
            or_(Event.title.ilike(pattern), Event.venue.ilike(pattern))
        )
    return db.scalars(query.order_by(Event.date)).all()


@router.get(
    "/{event_id}",
    response_model=EventRead,
    summary="Get an event",
    description=(
        "Returns a single event by ID, or 404 if it does not exist. "
        "In mock mode, looks up the sample events."
    ),
)
def get_event(event_id: int, db: Session = Depends(get_db)):
    if settings.MOCK_MODE:
        for event in MOCK_EVENTS:
            if event["id"] == event_id:
                return event
        raise HTTPException(status_code=404, detail="Event not found")

    return get_event_or_404(db, event_id)


@router.post(
    "",
    response_model=EventRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create an event",
    description=(
        "Creates an event. `tickets_left` starts equal to `total_tickets`. "
        "The creator is currently the first user, or a placeholder admin "
        "if no users exist."
    ),
)
def create_event(payload: EventCreate, db: Session = Depends(get_db)):
    # TODO: require an admin user here once auth is added
    creator = get_default_creator(db)
    event = Event(
        **payload.model_dump(),
        tickets_left=payload.total_tickets,
        created_by=creator.id,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


@router.put(
    "/{event_id}",
    response_model=EventRead,
    summary="Update an event",
    description=(
        "Updates only the fields sent. Changing `total_tickets` keeps the "
        "number of tickets already sold, and adjusts `tickets_left` to match. "
        "Returns 400 if `total_tickets` would drop below tickets sold, "
        "or 404 if the event does not exist."
    ),
)
def update_event(
    event_id: int, payload: EventUpdate, db: Session = Depends(get_db)
):
    # TODO: require an admin user here once auth is added
    event = get_event_or_404(db, event_id)
    data = payload.model_dump(exclude_unset=True)

    if "total_tickets" in data:
        sold = event.total_tickets - event.tickets_left
        if data["total_tickets"] < sold:
            raise HTTPException(
                status_code=400,
                detail=f"total_tickets cannot be less than tickets already sold ({sold})",
            )
        event.tickets_left = data["total_tickets"] - sold

    for field, value in data.items():
        setattr(event, field, value)

    db.commit()
    db.refresh(event)
    return event


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an event",
    description=(
        "Deletes an event. Returns 404 if it does not exist, or 409 if it "
        "already has bookings."
    ),
)
def delete_event(event_id: int, db: Session = Depends(get_db)):
    # TODO: require an admin user here once auth is added
    event = get_event_or_404(db, event_id)
    if event.bookings:
        raise HTTPException(
            status_code=409, detail="Cannot delete an event that has bookings"
        )
    db.delete(event)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
