from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class BookingCreate(BaseModel):
    event_id: str = Field(min_length=1)
    quantity: int = Field(ge=1, le=10)


class BookingEvent(BaseModel):
    id: str
    title: str
    venue: str
    date: datetime


class BookingRead(BaseModel):
    id: str
    user_id: str
    event_id: str
    quantity: int
    total_price: Decimal
    status: Literal["confirmed", "cancelled"]
    created_at: datetime
    # None only if the event document has been removed outside the API
    event: BookingEvent | None = None
