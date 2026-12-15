from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, engine
# Registers all models on Base.metadata before create_all
from app.models import Booking, Event, User
from app.routers import events
from app.routers import auth
from app.routers import bookings

__all__ = ["app", "Booking", "Event", "User"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="TiketiHub API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(events.router, prefix="/events", tags=["Events"])
app.include_router(auth.router)
app.include_router(bookings.router, prefix="/bookings", tags=["Bookings"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
