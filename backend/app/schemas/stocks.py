from datetime import date, datetime

from sqlmodel import SQLModel

from app.models.enums import Market


class StockLookupRequest(SQLModel):
    query: str


class StockCandidate(SQLModel):
    id: int | None = None
    ts_code: str
    symbol: str
    name: str
    market: Market
    industry: str | None = None
    area: str | None = None
    list_date: date | None = None
    is_active: bool = True
    exists: bool = False


class StockCreate(SQLModel):
    ts_code: str
    symbol: str
    name: str
    market: Market
    industry: str | None = None
    area: str | None = None
    list_date: date | None = None
    is_active: bool = True


class StockRead(SQLModel):
    id: int
    ts_code: str
    symbol: str
    name: str
    market: Market
    industry: str | None = None
    area: str | None = None
    list_date: date | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime
