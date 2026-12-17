from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class BookingCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"event_id": "aB3x9KqL2mNpR7tV", "quantity": 2}]}
    )

    event_id: str = Field(min_length=1)
    quantity: int = Field(ge=1, le=10)


class BookingEvent(BaseModel):
    id: str
    title: str
    venue: str
    date: datetime


class BookingRead(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": "Bk4Lm8Np2Qr6St0U",
                    "user_id": "Us9Wx3Yz7Ab1Cd5E",
                    "event_id": "aB3x9KqL2mNpR7tV",
                    "quantity": 2,
                    "total_price": "3000.00",
                    "status": "confirmed",
                    "created_at": "2026-12-16T14:30:00+00:00",
                    "event": {
                        "id": "aB3x9KqL2mNpR7tV",
                        "title": "Nairobi Jazz Night",
                        "venue": "Alliance Française, Nairobi",
                        "date": "2027-03-15T19:00:00",
                    },
                }
            ]
        }
    )

    id: str
    user_id: str
    event_id: str
    quantity: int
    total_price: Decimal
    status: Literal["confirmed", "cancelled"]
    created_at: datetime
    # None only if the event document has been removed outside the API
    event: BookingEvent | None = None