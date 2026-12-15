from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.auth import require_admin
from app.config import settings
from app.firebase_config import db
from app.mocks.events import MOCK_EVENTS
from app.schemas import EventCreate, EventRead, EventUpdate

router = APIRouter()

def get_event_or_404(event_id: str):
    doc_ref = db.collection("events").document(str(event_id))
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Event not found")
    return doc_ref, {"id": doc.id, **doc.to_dict()}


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
):
    if settings.MOCK_MODE:
        return filter_mock_events(category, search)

    events = [{"id": doc.id, **doc.to_dict()} for doc in db.collection("events").stream()]
    if category:
        events = [e for e in events if e.get("category", "").lower() == category.lower()]
    if search:
        term = search.lower()
        events = [
            e for e in events
            if term in e.get("title", "").lower() or term in e.get("venue", "").lower()
        ]
    return sorted(events, key=lambda e: e.get("date", ""))


@router.get(
    "/{event_id}",
    response_model=EventRead,
    summary="Get an event",
    description=(
        "Returns a single event by ID, or 404 if it does not exist. "
        "In mock mode, looks up the sample events."
    ),
)
def get_event(event_id: str):
    if settings.MOCK_MODE:
        for event in MOCK_EVENTS:
            if str(event["id"]) == str(event_id):
                return event
        raise HTTPException(status_code=404, detail="Event not found")

    _, event = get_event_or_404(event_id)
    return event

@router.post(
    "",
    response_model=EventRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create an event",
    description=(
        "Admin only. Creates an event with the logged-in admin as its creator. "
        "`tickets_left` starts equal to `total_tickets`. Returns 401 without a "
        "token and 403 for non-admin users."
    ),
)
def create_event(
    payload: EventCreate,
    current_user=Depends(require_admin),
):
    creator_id = current_user["id"] if isinstance(current_user, dict) else current_user.id
    event_data = {
        **payload.model_dump(mode="json"),
        "tickets_left": payload.total_tickets,
        "created_by": creator_id,
    }
    _, doc_ref = db.collection("events").add(event_data)
    return {"id": doc_ref.id, **event_data}

@router.put(
    "/{event_id}",
    response_model=EventRead,
    summary="Update an event",
    description=(
        "Admin only. Updates only the fields sent. Changing `total_tickets` "
        "keeps the number of tickets already sold, and adjusts `tickets_left` "
        "to match. Returns 400 if `total_tickets` would drop below tickets "
        "sold, or 404 if the event does not exist."
    ),
)
def update_event(
    event_id: str,
    payload: EventUpdate,
    current_user=Depends(require_admin),
):
    doc_ref, event = get_event_or_404(event_id)
    data = payload.model_dump(exclude_unset=True, mode="json")

    if "total_tickets" in data:
        sold = event["total_tickets"] - event["tickets_left"]
        if data["total_tickets"] < sold:
            raise HTTPException(
                status_code=400,
                detail=f"total_tickets cannot be less than tickets already sold ({sold})",
            )
        data["tickets_left"] = data["total_tickets"] - sold

    doc_ref.update(data)
    return {**event, **data}


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an event",
    description=(
        "Admin only. Deletes an event. Returns 404 if it does not exist, "
        "or 409 if it already has bookings."
    ),
)
def delete_event(
    event_id: str,
    current_user=Depends(require_admin),
):
    doc_ref, _ = get_event_or_404(event_id)
    has_bookings = list(
        db.collection("bookings").where("event_id", "==", str(event_id)).limit(1).stream()
    )
    if has_bookings:
        raise HTTPException(
            status_code=409, detail="Cannot delete an event that has bookings"
        )
    doc_ref.delete()
    return Response(status_code=status.HTTP_204_NO_CONTENT)