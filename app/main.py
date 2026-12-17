from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.firebase_config import init_firebase
from app.routers import events
from app.routers import auth
from app.routers import bookings

__all__ = ["app"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_firebase()
    yield


app = FastAPI(title="TiketiHub API", lifespan=lifespan)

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


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}