from datetime import date, datetime
from typing import Any

from sqlmodel import Field, SQLModel

from app.models.enums import AlertSeverity


class AlertStockRef(SQLModel):
    id: int
    ts_code: str
    name: str


class AlertEventRead(SQLModel):
    id: int
    user_id: int | None = None
    stock_id: int | None = None
    stock: AlertStockRef | None = None
    run_id: int | None = None
    monitor_type: str | None = None
    fingerprint: str | None = None
    severity: AlertSeverity
    title: str
    message: str
    score: float = 0
    status: str
    event_time: datetime
    raw_context: dict[str, Any] = Field(default_factory=dict)


class MonitorRunRead(SQLModel):
    id: int
    user_id: int | None = None
    status: str
    started_at: datetime
    finished_at: datetime | None = None
    checked_stocks: int = 0
    checked_holdings: int = 0
    checked_watchlist: int = 0
    created_events: int = 0
    skipped_duplicates: int = 0
    focus_count: int = 0
    source: str
    errors: list[dict[str, str]] = Field(default_factory=list)


class MonitorFocusRead(SQLModel):
    id: int
    user_id: int | None = None
    stock_id: int
    stock: AlertStockRef | None = None
    run_id: int | None = None
    is_focus: bool = True
    severity: AlertSeverity
    score: float
    event_count: int
    reasons: list[str] = Field(default_factory=list)
    raw_context: dict[str, Any] = Field(default_factory=dict)
    updated_at: datetime


class MonitorScanSnapshotRead(SQLModel):
    id: int
    user_id: int | None = None
    run_id: int | None = None
    scan_date: date
    scan_time: datetime
    summary_text: str
    score_index: dict[str, Any] = Field(default_factory=dict)
    raw_context: dict[str, Any] = Field(default_factory=dict)


class MonitorSettingRead(SQLModel):
    id: int
    user_id: int | None = None
    enabled: bool
    settings: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class MonitorSettingUpdate(SQLModel):
    enabled: bool | None = None
    settings: dict[str, Any] | None = None


class AlertScanResponse(SQLModel):
    run: MonitorRunRead
    created_events: list[AlertEventRead]
    focus_items: list[MonitorFocusRead]
    skipped_duplicates: int
    source: str
    errors: list[dict[str, str]] = Field(default_factory=list)
