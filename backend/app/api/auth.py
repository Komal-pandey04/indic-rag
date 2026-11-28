from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.security import client_key, create_token, hash_password, limiter, verify_password
from app.database.session import get_db
from app.models import Document, User
from app.retrieval import vector_store
from app.schemas.api import LoginIn, ProfileUpdate, RegisterIn, TokenOut, UserOut
from app.services.storage import get_storage

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _token(user: User) -> TokenOut:
    return TokenOut(access_token=create_token(user.id, user.token_version), user=UserOut.model_validate(user))


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    limiter.check("auth:" + client_key(request), get_settings().rate_limit_auth_per_min)
    email = body.email.lower()
    if db.execute(select(User).where(User.email == email)).scalar_one_or_none():
        raise HTTPException(409, "An account with this email already exists")
    user = User(email=email, name=body.name or email.split("@")[0], password_hash=hash_password(body.password), preferences={"theme": "system"})
    db.add(user); db.commit()
    return _token(user)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    limiter.check("auth:" + client_key(request), get_settings().rate_limit_auth_per_min)
    user = db.execute(select(User).where(User.email == body.email.lower())).scalar_one_or_none()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return _token(user)


@router.post("/logout", status_code=204)
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.token_version += 1  # invalidates every issued token for this user
    db.commit()


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.name is not None:
        user.name = body.name
    if body.preferences is not None:
        allowed = {"theme", "language_override", "voice_lang", "tts_enabled", "tts_rate"}
        user.preferences = {**(user.preferences or {}), **{k: v for k, v in body.preferences.items() if k in allowed}}
    db.commit()
    return user


@router.delete("/me", status_code=204)
def delete_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Full data deletion: files, vectors, then the user row (cascades to documents, chats, insights)."""
    for d in db.execute(select(Document).where(Document.user_id == user.id)).scalars():
        get_storage().delete(d.storage_key)
        vector_store.delete_document(d.embedding_collection, d.id)
    db.delete(user); db.commit()
