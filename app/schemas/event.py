from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str
    venue: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=50)
    date: datetime
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    total_tickets: int = Field(gt=0)
    image_url: str | None = None


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    venue: str
    category: str
    date: datetime
    price: Decimal
    total_tickets: int
    tickets_left: int
    image_url: str | None
    created_by: int
    created_at: datetime
