from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.api.deps import get_current_user
from app.core.database import get_session
from app.core.security import (
    create_session_token,
    hash_password,
    hash_token,
    session_expires_at,
    verify_password,
)
from app.models import User, UserSession
from app.schemas.users import LoginResponse, UserLogin, UserPasswordUpdate, UserRead

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserRead])
def list_users(session: Session = Depends(get_session)):
    return session.exec(select(User).order_by(User.id.desc())).all()


@router.post("/login", response_model=LoginResponse)
def login(payload: UserLogin, session: Session = Depends(get_session)):
    user = session.exec(select(User).where(User.username == payload.username)).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="User is inactive")
    token = create_session_token()
    expires_at = session_expires_at()
    user_session = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        expires_at=expires_at,
    )
    session.add(user_session)
    session.commit()
    return LoginResponse(token=token, expires_at=expires_at, user=user)


@router.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.get("/{user_id}", response_model=UserRead)
def get_user(user_id: int, session: Session = Depends(get_session)):
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.put("/{user_id}/password", response_model=UserRead)
def update_password(
    user_id: int,
    payload: UserPasswordUpdate,
    session: Session = Depends(get_session),
):
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.password_hash = hash_password(payload.password)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user
