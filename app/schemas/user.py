from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    # Optional because Google users have no password
    password: str | None = Field(default=None, min_length=8)
    auth_provider: Literal["email", "google"] = "email"


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    auth_provider: Literal["email", "google"]
    role: Literal["user", "admin"]
    created_at: datetime
