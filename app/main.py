from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.firebase_config import init_firebase
from app.routers import events
from app.routers import auth
from app.routers import bookings

__all__ = ["app"]

DESCRIPTION = """
The API behind **TiketiHub**, an event booking and ticketing platform for Nairobi.

- **Auth**: register, log in with email, and get the logged-in user.
- **Events**: browse and search events. Admins create, edit and delete them.
- **Bookings**: book 1 to 10 tickets, see your bookings and cancel them.

Protected routes need a token in the header: `Authorization: Bearer <token>`.
Click **Authorize** at the top right to try them here.
"""

TAGS = [
    {"name": "Auth", "description": "Accounts, login and tokens"},
    {"name": "Events", "description": "Browse events; admins manage them"},
    {"name": "Bookings", "description": "Book, view and cancel tickets"},
    {"name": "Health", "description": "Check the API is running"},
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_firebase()
    yield


app = FastAPI(
    title="TiketiHub API",
    version="1.0.0",
    description=DESCRIPTION,
    openapi_tags=TAGS,
    lifespan=lifespan,
)

# Allow the local site and any Vercel site
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(events.router, prefix="/events", tags=["Events"])
app.include_router(auth.router)
app.include_router(bookings.router, prefix="/bookings", tags=["Bookings"])


@app.get("/health", tags=["Health"], summary="Health check", description="Returns ok when the API is up.")
def health() -> dict[str, str]:
    return {"status": "ok"}