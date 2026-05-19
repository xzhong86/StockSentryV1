from datetime import datetime
from typing import Any

from sqlmodel import Field, SQLModel

from app.models.enums import AlertSeverity


class AlertStockRef(SQLModel):
    id: int
    ts_code: str
    name: str


class AlertRuleCreate(SQLModel):
    stock_id: int | None = None
    rule_type: str
    enabled: bool = True
    threshold: float | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    notify_email: bool = False


class AlertRuleUpdate(SQLModel):
    stock_id: int | None = None
    rule_type: str | None = None
    enabled: bool | None = None
    threshold: float | None = None
    params: dict[str, Any] | None = None
    notify_email: bool | None = None


class AlertRuleRead(SQLModel):
    id: int
    user_id: int | None = None
    stock_id: int | None = None
    stock: AlertStockRef | None = None
    rule_type: str
    enabled: bool
    threshold: float | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    notify_bark: bool
    notify_email: bool
    created_at: datetime
    updated_at: datetime


class AlertEventRead(SQLModel):
    id: int
    user_id: int | None = None
    stock_id: int | None = None
    stock: AlertStockRef | None = None
    rule_id: int | None = None
    severity: AlertSeverity
    title: str
    message: str
    status: str
    event_time: datetime
    raw_context: dict[str, Any] = Field(default_factory=dict)


class AlertScanResponse(SQLModel):
    checked_rules: int
    checked_strategies: int
    created_events: list[AlertEventRead]
    skipped_duplicates: int
    source: str
    errors: list[dict[str, str]] = Field(default_factory=list)
