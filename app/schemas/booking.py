from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class BookingCreate(BaseModel):
    event_id: int
    quantity: int = Field(ge=1, le=10)


class BookingEvent(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    venue: str
    date: datetime


class BookingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    event_id: int
    quantity: int
    total_price: Decimal
    status: Literal["confirmed", "cancelled"]
    created_at: datetime
    event: BookingEvent
