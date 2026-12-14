from app.auth import hash_password
from app.config import settings
from app.database import Base, SessionLocal, engine
from app.models.booking import Booking
from app.models.event import Event
from app.models.user import User


def seed_admin() -> None:
    email = settings.ADMIN_EMAIL.strip().lower()
    password = settings.ADMIN_PASSWORD
    if not email or not password:
        print("Set ADMIN_EMAIL and ADMIN_PASSWORD in .env first.")
        return

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if user:
            # An existing account is promoted rather than duplicated
            user.role = "admin"
            print(f"{email} already exists and is now an admin.")
        else:
            db.add(
                User(
                    name="Admin",
                    email=email,
                    password_hash=hash_password(password),
                    auth_provider="email",
                    role="admin",
                )
            )
            print(f"Admin {email} created.")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed_admin()