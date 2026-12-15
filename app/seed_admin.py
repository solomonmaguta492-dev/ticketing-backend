import sys

from app.auth import hash_password
from app.config import settings
from app.firebase_config import db

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_BYTES = 72

def seed_admin() -> None:
    email = settings.ADMIN_EMAIL.strip().lower()
    password = settings.ADMIN_PASSWORD
    if not email or not password:
        print("Set ADMIN_EMAIL and ADMIN_PASSWORD in .env first.")
        sys.exit(1)
    if len(password) < MIN_PASSWORD_LENGTH:
        print("ADMIN_PASSWORD must be at least 8 characters.")
        sys.exit(1)
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        print("ADMIN_PASSWORD must be at most 72 bytes.")
        sys.exit(1)

    docs = list(db.collection("users").where("email", "==", email).limit(1).stream())
    if docs:
        user_doc = docs[0]
        user = user_doc.to_dict()
        if user.get("role") == "admin":
            print(f"{email} is already an admin. Password unchanged.")
        else:
            # An existing account is promoted rather than duplicated
            db.collection("users").document(user_doc.id).update({"role": "admin"})
            print(f"{email} promoted to admin. Password unchanged.")
    else:
        db.collection("users").add(
            {
                "name": "Admin",
                "email": email,
                "password_hash": hash_password(password),
                "auth_provider": "email",
                "role": "admin",
            }
        )
        print(f"Admin {email} created.")


if __name__ == "__main__":
    seed_admin()