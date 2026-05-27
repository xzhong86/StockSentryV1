from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.api.deps import get_current_user
from app.core.database import get_session
from app.models import AlertEvent, MonitorFocus, MonitorRun, MonitorScanSnapshot, MonitorSetting, Stock, User
from app.models.base import utc_now
from app.monitor.service import MonitorService
from app.monitor.rules import (
    DEFAULT_MONITOR_SETTINGS,
    _history_lookback_days,
    _multi_month_new_low_months,
    _near_52_week_thresholds,
)
from app.schemas.alerts import (
    AlertEventRead,
    AlertScanResponse,
    AlertStockRef,
    MonitorFocusRead,
    MonitorRunRead,
    MonitorScanSnapshotRead,
    MonitorSettingRead,
    MonitorSettingUpdate,
)

router = APIRouter(prefix="/alerts", tags=["alerts"])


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


@router.get("/monitor/focus", response_model=list[MonitorFocusRead])
def list_monitor_focus(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    items = session.exec(
        select(MonitorFocus)
        .where(MonitorFocus.user_id == current_user.id)
        .order_by(MonitorFocus.score.desc(), MonitorFocus.updated_at.desc())
    ).all()
    return _build_focus_reads(session, current_user.id, items)


@router.get("/monitor/runs", response_model=list[MonitorRunRead])
def list_monitor_runs(
    limit: int = 20,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    safe_limit = min(max(limit, 1), 100)
    runs = session.exec(
        select(MonitorRun)
        .where(MonitorRun.user_id == current_user.id)
        .order_by(MonitorRun.started_at.desc(), MonitorRun.id.desc())
        .limit(safe_limit)
    ).all()
    return [_build_run_read(run) for run in runs]


@router.get("/monitor/snapshots", response_model=list[MonitorScanSnapshotRead])
def list_monitor_snapshots(
    limit: int = 20,
    daily_latest: bool = False,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    safe_limit = min(max(limit, 1), 100)
    query_limit = 500 if daily_latest else safe_limit
    snapshots = session.exec(
        select(MonitorScanSnapshot)
        .where(MonitorScanSnapshot.user_id == current_user.id)
        .order_by(MonitorScanSnapshot.scan_time.desc(), MonitorScanSnapshot.id.desc())
        .limit(query_limit)
    ).all()
    if daily_latest:
        seen_dates = set()
        daily_snapshots = []
        for snapshot in snapshots:
            if snapshot.scan_date in seen_dates:
                continue
            seen_dates.add(snapshot.scan_date)
            daily_snapshots.append(snapshot)
            if len(daily_snapshots) >= safe_limit:
                break
        snapshots = daily_snapshots
    return [_build_snapshot_read(snapshot) for snapshot in snapshots]


@router.get("/monitor/settings", response_model=MonitorSettingRead)
def get_monitor_settings(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    setting = _get_or_create_setting(session, current_user.id)
    return _build_setting_read(setting)


@router.put("/monitor/settings", response_model=MonitorSettingRead)
def update_monitor_settings(
    payload: MonitorSettingUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    setting = _get_or_create_setting(session, current_user.id)
    if payload.enabled is not None:
        setting.enabled = payload.enabled
    if payload.settings is not None:
        setting.settings = _merge_monitor_settings(payload.settings)
    setting.updated_at = utc_now()
    session.add(setting)
    session.commit()
    session.refresh(setting)
    return _build_setting_read(setting)


@router.post("/scan", response_model=AlertScanResponse)
async def scan_alerts(
    send_notifications: bool = True,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    result = await MonitorService(session).scan_user(current_user.id, send_notifications=send_notifications)
    return AlertScanResponse(
        run=_build_run_read(result.run),
        created_events=_build_event_reads(session, current_user.id, result.created_events),
        focus_items=_build_focus_reads(session, current_user.id, result.focus_items),
        skipped_duplicates=result.skipped_duplicates,
        source=result.source,
        errors=result.errors,
    )


def _get_or_create_setting(session: Session, user_id: int | None) -> MonitorSetting:
    setting = session.exec(select(MonitorSetting).where(MonitorSetting.user_id == user_id)).first()
    if setting is not None:
        return setting
    setting = MonitorSetting(user_id=user_id, enabled=True, settings=DEFAULT_MONITOR_SETTINGS.copy())
    session.add(setting)
    session.commit()
    session.refresh(setting)
    return setting


def _build_event_reads(session: Session, user_id: int, events: list[AlertEvent]) -> list[AlertEventRead]:
    stocks = _stock_map(session, user_id, [event.stock_id for event in events])
    return [_build_event_read(event, stocks) for event in events]


def _build_event_read(event: AlertEvent, stocks: dict[int, Stock]) -> AlertEventRead:
    return AlertEventRead(
        id=event.id or 0,
        user_id=event.user_id,
        stock_id=event.stock_id,
        stock=_build_stock_ref(stocks.get(event.stock_id)) if event.stock_id is not None else None,
        run_id=event.run_id,
        monitor_type=event.monitor_type,
        fingerprint=event.fingerprint,
        severity=event.severity,
        title=event.title,
        message=event.message,
        score=event.score,
        status=event.status,
        event_time=event.event_time,
        raw_context=event.raw_context,
    )


def _build_focus_reads(session: Session, user_id: int, items: list[MonitorFocus]) -> list[MonitorFocusRead]:
    stocks = _stock_map(session, user_id, [item.stock_id for item in items])
    return [_build_focus_read(item, stocks) for item in items]


def _build_focus_read(item: MonitorFocus, stocks: dict[int, Stock]) -> MonitorFocusRead:
    return MonitorFocusRead(
        id=item.id or 0,
        user_id=item.user_id,
        stock_id=item.stock_id,
        stock=_build_stock_ref(stocks.get(item.stock_id)),
        run_id=item.run_id,
        is_focus=item.raw_context.get("is_focus") is not False,
        severity=item.severity,
        score=item.score,
        event_count=item.event_count,
        reasons=item.reasons,
        raw_context=item.raw_context,
        updated_at=item.updated_at,
    )


def _build_run_read(run: MonitorRun) -> MonitorRunRead:
    return MonitorRunRead(
        id=run.id or 0,
        user_id=run.user_id,
        status=run.status,
        started_at=run.started_at,
        finished_at=run.finished_at,
        checked_stocks=run.checked_stocks,
        checked_holdings=run.checked_holdings,
        checked_watchlist=run.checked_watchlist,
        created_events=run.created_events,
        skipped_duplicates=run.skipped_duplicates,
        focus_count=run.focus_count,
        source=run.source,
        errors=run.errors,
    )


def _build_snapshot_read(snapshot: MonitorScanSnapshot) -> MonitorScanSnapshotRead:
    return MonitorScanSnapshotRead(
        id=snapshot.id or 0,
        user_id=snapshot.user_id,
        run_id=snapshot.run_id,
        scan_date=snapshot.scan_date,
        scan_time=snapshot.scan_time,
        summary_text=snapshot.summary_text,
        score_index=snapshot.score_index,
        raw_context=snapshot.raw_context,
    )


def _build_setting_read(setting: MonitorSetting) -> MonitorSettingRead:
    return MonitorSettingRead(
        id=setting.id or 0,
        user_id=setting.user_id,
        enabled=setting.enabled,
        settings=_merge_monitor_settings(setting.settings),
        created_at=setting.created_at,
        updated_at=setting.updated_at,
    )


def _merge_monitor_settings(settings: dict | None) -> dict:
    merged = {**DEFAULT_MONITOR_SETTINGS, **(settings or {})}
    enabled_rules = merged.get("enabled_rules")
    merged["enabled_rules"] = {
        **DEFAULT_MONITOR_SETTINGS["enabled_rules"],
        **(enabled_rules if isinstance(enabled_rules, dict) else {}),
    }
    rule_target_groups = merged.get("rule_target_groups")
    merged["rule_target_groups"] = {
        **DEFAULT_MONITOR_SETTINGS["rule_target_groups"],
        **(rule_target_groups if isinstance(rule_target_groups, dict) else {}),
    }
    focus_score_multipliers = merged.get("focus_score_multipliers")
    merged["focus_score_multipliers"] = {
        **DEFAULT_MONITOR_SETTINGS["focus_score_multipliers"],
        **(focus_score_multipliers if isinstance(focus_score_multipliers, dict) else {}),
    }
    if not isinstance(merged.get("price_anchor_offsets"), list) or len(merged["price_anchor_offsets"]) != 6:
        merged["price_anchor_offsets"] = DEFAULT_MONITOR_SETTINGS["price_anchor_offsets"]
    if not isinstance(merged.get("price_anchor_multipliers"), list) or len(merged["price_anchor_multipliers"]) != 7:
        merged["price_anchor_multipliers"] = DEFAULT_MONITOR_SETTINGS["price_anchor_multipliers"]
    try:
        merged["price_anchor_default_multiplier"] = float(merged.get("price_anchor_default_multiplier"))
    except (TypeError, ValueError):
        merged["price_anchor_default_multiplier"] = DEFAULT_MONITOR_SETTINGS["price_anchor_default_multiplier"]
    merged["multi_month_new_low_windows"] = _multi_month_new_low_months(merged.get("multi_month_new_low_windows"))
    merged["near_52_week_extreme_thresholds"] = _near_52_week_thresholds(
        merged.get("near_52_week_extreme_thresholds")
    )
    merged["history_lookback_days"] = _history_lookback_days(merged.get("history_lookback_days"))
    return merged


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
