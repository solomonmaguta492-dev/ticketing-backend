import os
from pathlib import Path

import firebase_admin
from dotenv import load_dotenv
from firebase_admin import auth, credentials, firestore
from google.auth.credentials import AnonymousCredentials
from google.cloud import firestore as google_firestore

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_KEY_PATH = BASE_DIR / "serviceAccountKey.json"
PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "tiketihub-7922d")
CRED_PATH = os.getenv("FIREBASE_CREDENTIALS_PATH", str(DEFAULT_KEY_PATH))


def init_firebase() -> None:
    if firebase_admin._apps:
        return
    if os.path.exists(CRED_PATH):
        firebase_admin.initialize_app(
            credentials.Certificate(CRED_PATH), {"projectId": PROJECT_ID}
        )
    else:
        firebase_admin.initialize_app(options={"projectId": PROJECT_ID})


def create_db():
    if os.path.exists(CRED_PATH):
        return firestore.client()
    # No key file (tests and CI): a client that never logs in, tests swap in fake_db
    return google_firestore.Client(project=PROJECT_ID, credentials=AnonymousCredentials())


init_firebase()
db = create_db()


def verify_firebase_token(id_token: str) -> dict:
    decoded_token = auth.verify_id_token(id_token)
    uid = decoded_token["uid"]

    user_snapshot = db.collection("users").document(uid).get()
    user_data = user_snapshot.to_dict() if user_snapshot.exists else {}

    return {
        "uid": uid,
        "email": decoded_token.get("email", ""),
        "name": user_data.get("name") or decoded_token.get("name", ""),
        "role": user_data.get("role", "user"),
    }


def is_admin_user(uid: str) -> bool:
    user_snapshot = db.collection("users").document(uid).get()
    if not user_snapshot.exists:
        return False
    return user_snapshot.to_dict().get("role") == "admin"