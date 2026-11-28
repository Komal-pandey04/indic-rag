import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.database.session import get_db
from app.models import Document, User


def get_current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Not authenticated")
    try:
        payload = decode_token(authorization.split(" ", 1)[1])
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired token")
    user = db.get(User, payload.get("sub"))
    if not user or user.token_version != payload.get("tv"):
        raise HTTPException(401, "Session expired, please log in again")
    return user


def get_owned_document(document_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Document:
    doc = db.get(Document, document_id)
    if not doc or doc.user_id != user.id:  # 404 (not 403) so existence is not leaked across users
        raise HTTPException(404, "Document not found")
    return doc
