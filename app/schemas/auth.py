from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"name": "Jane Wanjiku", "email": "jane@example.com", "password": "secret123"}
            ]
        }
    )

    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=255)
    # bcrypt only uses the first 72 bytes of a password
    password: str = Field(min_length=6, max_length=72)


class UserOut(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": "Us9Wx3Yz7Ab1Cd5E",
                    "name": "Jane Wanjiku",
                    "email": "jane@example.com",
                    "auth_provider": "email",
                    "role": "user",
                }
            ]
        },
    )

    id: str
    name: str
    email: str
    auth_provider: str
    role: str


class Token(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...", "token_type": "bearer"}]
        }
    )

    access_token: str
    token_type: str = "bearer"