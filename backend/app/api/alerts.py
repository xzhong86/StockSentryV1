from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.alerts.service import AlertMonitor
from app.api.deps import get_current_user
from app.core.database import get_session
from app.models import AlertEvent, AlertRule, Stock, User
from app.models.base import utc_now
from app.schemas.alerts import (
    AlertEventRead,
    AlertRuleCreate,
    AlertRuleRead,
    AlertRuleUpdate,
    AlertScanResponse,
    AlertStockRef,
)

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("/rules", response_model=list[AlertRuleRead])
def list_alert_rules(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    rules = session.exec(
        select(AlertRule)
        .where(AlertRule.user_id == current_user.id)
        .order_by(AlertRule.enabled.desc(), AlertRule.id.desc())
    ).all()
    return _build_rule_reads(session, current_user.id, rules)


@router.post("/rules", response_model=AlertRuleRead)
def create_alert_rule(
    payload: AlertRuleCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    _ensure_user_stock(session, current_user.id, payload.stock_id)
    rule = AlertRule(**payload.model_dump(exclude={"notify_bark"}), user_id=current_user.id, notify_bark=True)
    session.add(rule)
    session.commit()
    session.refresh(rule)
    return _build_rule_read(rule, _stock_map(session, current_user.id, [rule.stock_id]))


@router.put("/rules/{rule_id}", response_model=AlertRuleRead)
def update_alert_rule(
    rule_id: int,
    payload: AlertRuleUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    rule = _get_user_rule(session, rule_id, current_user.id)
    data = payload.model_dump(exclude_unset=True, exclude={"notify_bark"})
    if "stock_id" in data:
        _ensure_user_stock(session, current_user.id, data["stock_id"])
    for key, value in data.items():
        setattr(rule, key, value)
    rule.updated_at = utc_now()
    session.add(rule)
    session.commit()
    session.refresh(rule)
    return _build_rule_read(rule, _stock_map(session, current_user.id, [rule.stock_id]))


@router.delete("/rules/{rule_id}")
def delete_alert_rule(
    rule_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    rule = _get_user_rule(session, rule_id, current_user.id)
    session.delete(rule)
    session.commit()
    return {"message": "Deleted"}


@router.get("/events", response_model=list[AlertEventRead])
def list_alert_events(
    limit: int = 50,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    safe_limit = min(max(limit, 1), 200)
    events = session.exec(
        select(AlertEvent)
        .where(AlertEvent.user_id == current_user.id)
        .order_by(AlertEvent.event_time.desc(), AlertEvent.id.desc())
        .limit(safe_limit)
    ).all()
    return _build_event_reads(session, current_user.id, events)


@router.put("/events/{event_id}/status", response_model=AlertEventRead)
def update_alert_event_status(
    event_id: int,
    status: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    event = session.get(AlertEvent, event_id)
    if not event or event.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Alert event not found")
    event.status = status
    session.add(event)
    session.commit()
    session.refresh(event)
    return _build_event_read(event, _stock_map(session, current_user.id, [event.stock_id]))


@router.post("/scan", response_model=AlertScanResponse)
async def scan_alerts(
    send_notifications: bool = True,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    result = await AlertMonitor(session).scan_user(current_user.id, send_notifications=send_notifications)
    return AlertScanResponse(
        checked_rules=result.checked_rules,
        checked_strategies=result.checked_strategies,
        created_events=_build_event_reads(session, current_user.id, result.created_events),
        skipped_duplicates=result.skipped_duplicates,
        source=result.source,
        errors=result.errors,
    )


def _get_user_rule(session: Session, rule_id: int, user_id: int) -> AlertRule:
    rule = session.get(AlertRule, rule_id)
    if not rule or rule.user_id != user_id:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    return rule


def _ensure_user_stock(session: Session, user_id: int, stock_id: int | None) -> None:
    if stock_id is None:
        return
    stock = session.get(Stock, stock_id)
    if not stock or stock.user_id != user_id:
        raise HTTPException(status_code=404, detail="Stock not found")


def _build_rule_reads(session: Session, user_id: int, rules: list[AlertRule]) -> list[AlertRuleRead]:
    stocks = _stock_map(session, user_id, [rule.stock_id for rule in rules])
    return [_build_rule_read(rule, stocks) for rule in rules]


def _build_rule_read(rule: AlertRule, stocks: dict[int, Stock]) -> AlertRuleRead:
    return AlertRuleRead(
        id=rule.id or 0,
        user_id=rule.user_id,
        stock_id=rule.stock_id,
        stock=_build_stock_ref(stocks.get(rule.stock_id)) if rule.stock_id is not None else None,
        rule_type=rule.rule_type,
        enabled=rule.enabled,
        threshold=rule.threshold,
        params=rule.params,
        notify_bark=rule.notify_bark,
        notify_email=rule.notify_email,
        created_at=rule.created_at,
        updated_at=rule.updated_at,
    )


def _build_event_reads(session: Session, user_id: int, events: list[AlertEvent]) -> list[AlertEventRead]:
    stocks = _stock_map(session, user_id, [event.stock_id for event in events])
    return [_build_event_read(event, stocks) for event in events]


def _build_event_read(event: AlertEvent, stocks: dict[int, Stock]) -> AlertEventRead:
    return AlertEventRead(
        id=event.id or 0,
        user_id=event.user_id,
        stock_id=event.stock_id,
        stock=_build_stock_ref(stocks.get(event.stock_id)) if event.stock_id is not None else None,
        rule_id=event.rule_id,
        severity=event.severity,
        title=event.title,
        message=event.message,
        status=event.status,
        event_time=event.event_time,
        raw_context=event.raw_context,
    )


def _stock_map(session: Session, user_id: int, stock_ids: list[int | None]) -> dict[int, Stock]:
    ids = [stock_id for stock_id in stock_ids if stock_id is not None]
    if not ids:
        return {}
    stocks = session.exec(
        select(Stock).where((Stock.user_id == user_id) & (Stock.id.in_(ids)))
    ).all()
    return {stock.id: stock for stock in stocks if stock.id is not None}


def _build_stock_ref(stock: Stock | None) -> AlertStockRef | None:
    if stock is None or stock.id is None:
        return None
    return AlertStockRef(id=stock.id, ts_code=stock.ts_code, name=stock.name)
