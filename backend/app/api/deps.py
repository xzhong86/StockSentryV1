from datetime import datetime, timezone

from fastapi import Depends, Header, HTTPException
from sqlmodel import Session, select

from app.core.database import get_session
from app.core.security import hash_token
from app.models import User, UserSession


def get_current_user(
    authorization: str | None = Header(default=None),
    session: Session = Depends(get_session),
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing authorization token")

    token = authorization.removeprefix("Bearer ").strip()
    token_hash = hash_token(token)
    user_session = session.exec(
        select(UserSession).where(UserSession.token_hash == token_hash)
    ).first()

    if not user_session or user_session.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Session expired or invalid")

    now = datetime.now(timezone.utc)
    expires_at = user_session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(status_code=401, detail="Session expired or invalid")

    user = session.get(User, user_session.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User is inactive or missing")
    return user
