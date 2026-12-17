from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from app.auth import create_access_token, get_current_user, hash_password, verify_password
from app.firebase_config import db
from app.schemas.auth import RegisterRequest, Token, UserOut

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
    description=(
        "Creates an account with name, email and password. The email is saved "
        "in lower case and the password is stored as a bcrypt hash, never as "
        "plain text. New users get the `user` role."
    ),
    responses={
        400: {"description": "Email is already registered"},
        422: {"description": "A field is missing or the email is not valid"},
    },
)
def register(data: RegisterRequest):
    email = data.email.strip().lower()
    if list(db.collection("users").where("email", "==", email).limit(1).stream()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email is already registered",
        )

    user_data = {
        "name": data.name.strip(),
        "email": email,
        "password_hash": hash_password(data.password),
        "auth_provider": "email",
        "role": "user",
    }
    _, doc_ref = db.collection("users").add(user_data)
    return {"id": doc_ref.id, **user_data}


@router.post(
    "/login",
    response_model=Token,
    summary="Log in and get a token",
    description=(
        "Send the email as `username` plus the `password`, as form data. "
        "Returns a bearer token valid for 60 minutes. The Authorize button "
        "at the top of this page uses this route."
    ),
    responses={401: {"description": "Incorrect email or password"}},
)
def login(form: OAuth2PasswordRequestForm = Depends()):
    email = form.username.strip().lower()
    docs = list(db.collection("users").where("email", "==", email).limit(1).stream())
    user_doc = docs[0] if docs else None
    user = user_doc.to_dict() if user_doc else None

    if user is None or not verify_password(form.password, user.get("password_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return {"access_token": create_access_token(user_doc.id), "token_type": "bearer"}


@router.get(
    "/me",
    response_model=UserOut,
    summary="Get the logged-in user",
    description="Returns the user that owns the bearer token: id, name, email, sign-in type and role.",
    responses={401: {"description": "Missing, invalid or expired token"}},
)
def me(current_user=Depends(get_current_user)):
    return current_user