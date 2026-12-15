from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=255)
    # bcrypt only uses the first 72 bytes of a password
    password: str = Field(min_length=6, max_length=72)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str | int
    name: str
    email: str
    auth_provider: str
    role: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"