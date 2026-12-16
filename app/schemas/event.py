from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Sample values shown in the example boxes on /docs
EVENT_EXAMPLE = {
    "title": "Nairobi Jazz Night",
    "description": "An evening of live jazz with local and regional bands.",
    "venue": "Alliance Française, Nairobi",
    "category": "Music",
    "date": "2027-03-15T19:00:00",
    "price": "1500.00",
    "total_tickets": 100,
    "image_url": "https://example.com/jazz-night.jpg",
}


class EventCreate(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [EVENT_EXAMPLE]})

    title: str = Field(min_length=1, max_length=200)
    description: str
    venue: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=50)
    date: datetime
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    total_tickets: int = Field(gt=0)
    image_url: str | None = None


class EventUpdate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"price": "2000.00", "total_tickets": 150}]}
    )

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    venue: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, min_length=1, max_length=50)
    date: datetime | None = None
    price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    total_tickets: int | None = Field(default=None, gt=0)
    image_url: str | None = None

    # Fields may be omitted, but only image_url may be set to null
    @field_validator(
        "title",
        "description",
        "venue",
        "category",
        "date",
        "price",
        "total_tickets",
    )
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("may be omitted but not set to null")
        return value


class EventRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": "aB3x9KqL2mNpR7tV",
                    **EVENT_EXAMPLE,
                    "tickets_left": 58,
                    "created_by": "Xy7Pq2Lm9Rt4Vw1Z",
                    "created_at": "2026-12-14T10:00:00",
                }
            ]
        },
    )

    id: str
    title: str
    description: str
    venue: str
    category: str
    date: datetime
    price: Decimal
    total_tickets: int
    tickets_left: int
    image_url: str | None = None
    created_by: str | int
    created_at: datetime | None = None