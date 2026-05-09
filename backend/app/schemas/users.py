from datetime import datetime

from sqlmodel import SQLModel


class UserLogin(SQLModel):
    username: str
    password: str


class UserRead(SQLModel):
    id: int
    username: str
    display_name: str | None = None
    email: str | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class LoginResponse(SQLModel):
    token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserRead


class UserPasswordUpdate(SQLModel):
    password: str
