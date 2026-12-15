import os
from pathlib import Path
import firebase_admin
from firebase_admin import credentials, firestore, auth
from dotenv import load_dotenv

# 1. Load environment variables from backend/.env if present
load_dotenv()

# 2. Resolve the path to serviceAccountKey.json reliably (works from any working directory)
BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_KEY_PATH = BASE_DIR / "serviceAccountKey.json"
PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "tiketihub-7922d")


def init_firebase() -> None:
    """
    Initializes the Firebase Admin SDK once per process.
    Uses serviceAccountKey.json when available, and falls back cleanly
    so automated tests (pytest) never crash on missing local key files.
    """
    if firebase_admin._apps:
        return

    cred_path = os.getenv("FIREBASE_CREDENTIALS", str(DEFAULT_KEY_PATH))

    if os.path.exists(cred_path):
        cred = credentials.Certificate(cred_path)
        firebase_admin.initialize_app(cred, {"projectId": PROJECT_ID})
    else:
        # Fallback for CI/CD or pytest environments using mocks/emulators
        firebase_admin.initialize_app(options={"projectId": PROJECT_ID})


# Initialize immediately on import and expose a shared Firestore client
init_firebase()
db = firestore.client()


def verify_firebase_token(id_token: str) -> dict:
    """
    Verifies a Firebase ID token sent from the React frontend
    (via Authorization: Bearer <token>) and fetches the user's
    role ('user' or 'admin') from the Firestore 'users' collection.
    """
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
    """
    Helper to check whether a given Firebase UID has admin privileges
    in the Firestore 'users' collection.
    """
    user_snapshot = db.collection("users").document(uid).get()
    if not user_snapshot.exists:
        return False
    return user_snapshot.to_dict().get("role") == "admin"