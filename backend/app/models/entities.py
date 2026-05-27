from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import Column
from sqlalchemy.types import JSON
from sqlmodel import Field, Relationship, SQLModel

from app.models.base import TimestampMixin, utc_now
from app.models.enums import (
    AiStyle,
    AlertSeverity,
    AttentionLevel,
    Market,
    ReportStatus,
    ReportType,
    TradeType,
)


class Stock(TimestampMixin, SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="user.id", index=True)
    ts_code: str = Field(index=True)
    symbol: str = Field(index=True)
    name: str
    market: Market
    industry: str | None = None
    sw_l1_code: str | None = None
    sw_l1_name: str | None = None
    sw_l2_code: str | None = None
    sw_l2_name: str | None = None
    sw_l3_code: str | None = None
    sw_l3_name: str | None = None
    area: str | None = None
    list_date: date | None = None
    shares_outstanding: float | None = None
    eps_ttm: float | None = None
    revenue_ttm: float | None = None
    net_income_ttm: float | None = None
    book_value_per_share: float | None = None
    dividend_per_share: float | None = None
    roe: float | None = None
    fundamentals_updated_at: datetime | None = None
    is_active: bool = True

    watchlist_items: list["WatchlistItem"] = Relationship(back_populates="stock")
    holdings: list["Holding"] = Relationship(back_populates="stock")
    user: Optional["User"] = Relationship(back_populates="stocks")


class User(TimestampMixin, SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)
    password_hash: str
    display_name: str | None = None
    email: str | None = Field(default=None, index=True)
    is_active: bool = True

    stocks: list["Stock"] = Relationship(back_populates="user")
    watchlist_items: list["WatchlistItem"] = Relationship(back_populates="user")
    holdings: list["Holding"] = Relationship(back_populates="user")
    sessions: list["UserSession"] = Relationship(back_populates="user")


class UserSession(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    token_hash: str = Field(index=True, unique=True)
    expires_at: datetime
    revoked_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)

    user: User = Relationship(back_populates="sessions")


class WatchlistGroup(TimestampMixin, SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)
    description: str | None = None
    sort_order: int = 0

    items: list["WatchlistItem"] = Relationship(back_populates="group")


class AiAnalysisProfile(TimestampMixin, SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    scope: str = "global"
    style: AiStyle = AiStyle.BALANCED
    focus_areas: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    avoid_areas: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    custom_instruction: str | None = None
    report_length: str = "standard"
    advice_level: str = "review_only"


class WatchlistItem(TimestampMixin, SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="user.id", index=True)
    stock_id: int = Field(foreign_key="stock.id", index=True)
    group_id: int | None = Field(default=None, foreign_key="watchlistgroup.id")
    attention_level: AttentionLevel = AttentionLevel.MEDIUM
    focus_type: str | None = None
    price_anchor: float | None = None
    reason: str | None = None
    tags: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    note: str | None = None
    analysis_report: str | None = None
    ai_profile_id: int | None = Field(default=None, foreign_key="aianalysisprofile.id")

    stock: Stock = Relationship(back_populates="watchlist_items")
    user: User | None = Relationship(back_populates="watchlist_items")
    group: WatchlistGroup | None = Relationship(back_populates="items")


class Holding(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="user.id", index=True)
    stock_id: int = Field(foreign_key="stock.id", index=True)
    quantity: int = 0
    average_cost: float = 0
    broker: str | None = None
    trade_strategy: str | None = None
    position_note: str | None = None
    updated_at: datetime = Field(default_factory=utc_now)

    stock: Stock = Relationship(back_populates="holdings")
    user: User | None = Relationship(back_populates="holdings")


class HoldingHistory(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="user.id", index=True)
    stock_id: int = Field(foreign_key="stock.id", index=True)
    holding_id: int | None = Field(default=None, foreign_key="holding.id", index=True)
    quantity: int = 0
    average_cost: float = 0
    broker: str | None = None
    trade_strategy: str | None = None
    position_note: str | None = None
    updated_at: datetime = Field(default_factory=utc_now)
    archived_at: datetime = Field(default_factory=utc_now, index=True)


class TradeRecord(TimestampMixin, SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="user.id", index=True)
    stock_id: int = Field(foreign_key="stock.id", index=True)
    trade_type: TradeType
    trade_date: date
    price: float
    quantity: int
    amount: float
    fee: float = 0
    reason: str | None = None
    note: str | None = None


class MarketSnapshot(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    stock_id: int = Field(foreign_key="stock.id", index=True)
    trade_date: date = Field(index=True)
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    pre_close: float | None = None
    change: float | None = None
    pct_chg: float | None = None
    volume: float | None = None
    amount: float | None = None
    source: str
    fetched_at: datetime = Field(default_factory=utc_now)


class NewsItem(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    stock_id: int | None = Field(default=None, foreign_key="stock.id", index=True)
    title: str
    summary: str | None = None
    url: str | None = None
    source: str
    published_at: datetime | None = None
    importance_level: str = "normal"
    raw_content: str | None = None
    fetched_at: datetime = Field(default_factory=utc_now)


class AlertEvent(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="user.id", index=True)
    stock_id: int | None = Field(default=None, foreign_key="stock.id", index=True)
    run_id: int | None = Field(default=None, foreign_key="monitorrun.id", index=True)
    monitor_type: str | None = Field(default=None, index=True)
    fingerprint: str | None = Field(default=None, index=True)
    severity: AlertSeverity = AlertSeverity.INFO
    title: str
    message: str
    score: float = 0
    status: str = "new"
    event_time: datetime = Field(default_factory=utc_now)
    raw_context: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))


class MonitorRun(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="user.id", index=True)
    status: str = "running"
    started_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime | None = None
    checked_stocks: int = 0
    checked_holdings: int = 0
    checked_watchlist: int = 0
    created_events: int = 0
    skipped_duplicates: int = 0
    focus_count: int = 0
    source: str = "unavailable"
    errors: list[dict[str, str]] = Field(default_factory=list, sa_column=Column(JSON))


class MonitorFocus(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="user.id", index=True)
    stock_id: int = Field(foreign_key="stock.id", index=True)
    run_id: int | None = Field(default=None, foreign_key="monitorrun.id", index=True)
    severity: AlertSeverity = AlertSeverity.WATCH
    score: float = 0
    event_count: int = 0
    reasons: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    raw_context: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=utc_now, index=True)


class MonitorScanSnapshot(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="user.id", index=True)
    run_id: int | None = Field(default=None, foreign_key="monitorrun.id", index=True)
    scan_date: date = Field(default_factory=date.today, index=True)
    scan_time: datetime = Field(default_factory=utc_now, index=True)
    summary_text: str = ""
    score_index: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    raw_context: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))


class MonitorSetting(TimestampMixin, SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="user.id", index=True)
    enabled: bool = True
    settings: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))


class Report(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="user.id", index=True)
    report_type: ReportType
    title: str
    summary: str | None = None
    content_markdown: str
    content_html: str | None = None
    ai_model: str | None = None
    prompt_profile: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    status: ReportStatus = ReportStatus.COMPLETED
    generated_at: datetime = Field(default_factory=utc_now)
    sent_email: bool = False
    sent_bark: bool = False


class SystemSetting(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="user.id", index=True)
    key: str = Field(index=True, unique=True)
    value: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=utc_now)
