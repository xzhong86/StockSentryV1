from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from sqlmodel import Session, delete, select

from app.models import AlertEvent, Holding, MonitorFocus, MonitorRun, MonitorSetting, Stock, WatchlistItem
from app.models.base import utc_now
from app.models.enums import AlertSeverity
from app.notifications.bark import BarkNotifier
from app.providers.manager import provider_manager


MONITOR_HOLDING_COST_DEVIATION = "holding_cost_deviation"
MONITOR_CONSECUTIVE_MOVE = "consecutive_move"
MONITOR_NEW_EXTREME = "new_extreme"
MONITOR_WATCHLIST_NEW_LOW = "watchlist_new_low"

TARGET_GROUP_HOLDING = "holding"
TARGET_GROUP_ALL_WATCHLIST = "all_watchlist"
TARGET_GROUP_HIGH_ATTENTION = "high_attention"
TARGET_GROUP_MEDIUM_HIGH_ATTENTION = "medium_high_attention"

DEFAULT_MONITOR_SETTINGS: dict[str, Any] = {
    "cooldown_minutes": 240,
    "focus_score_threshold": 55,
    "holding_cost_drop_pct": 8,
    "holding_cost_rise_pct": 12,
    "consecutive_days": 3,
    "holding_extreme_windows": [5, 10, 20],
    "watchlist_new_low_windows": [21, 63, 126],
    "history_lookback_days": 190,
    "ai_summary_enabled": False,
    "enabled_rules": {
        MONITOR_HOLDING_COST_DEVIATION: True,
        MONITOR_CONSECUTIVE_MOVE: True,
        MONITOR_NEW_EXTREME: True,
        MONITOR_WATCHLIST_NEW_LOW: True,
    },
    "rule_target_groups": {
        MONITOR_CONSECUTIVE_MOVE: [TARGET_GROUP_HOLDING],
        MONITOR_NEW_EXTREME: [TARGET_GROUP_HOLDING],
        MONITOR_WATCHLIST_NEW_LOW: [TARGET_GROUP_ALL_WATCHLIST],
    },
}


@dataclass
class AlertQuote:
    price: float | None = None
    change_percent: float | None = None
    source: str = "unavailable"
    raw: dict[str, Any] | None = None


@dataclass
class KlinePoint:
    trade_date: date
    high: float
    low: float
    close: float
    pct_chg: float | None = None


@dataclass
class StockMonitorFeatures:
    stock: Stock
    quote: AlertQuote
    history: list[KlinePoint]
    current_price: float | None
    consecutive_up_days: int = 0
    consecutive_down_days: int = 0
    new_high_windows: list[int] = field(default_factory=list)
    new_low_windows: list[int] = field(default_factory=list)
    source: str = "unavailable"
    errors: list[dict[str, str]] = field(default_factory=list)


@dataclass
class AlertScanResult:
    run: MonitorRun
    created_events: list[AlertEvent]
    focus_items: list[MonitorFocus]
    skipped_duplicates: int
    source: str
    errors: list[dict[str, str]]


@dataclass
class MonitorCandidate:
    stock: Stock
    monitor_type: str
    fingerprint: str
    severity: AlertSeverity
    title: str
    message: str
    score: float
    context: dict[str, Any]


class AlertMonitor:
    def __init__(self, session: Session) -> None:
        self.session = session

    async def scan_user(self, user_id: int, send_notifications: bool = True) -> AlertScanResult:
        monitor_setting = _get_or_create_setting(self.session, user_id)
        settings = _merge_settings(monitor_setting)
        run = MonitorRun(user_id=user_id, status="running")
        self.session.add(run)
        self.session.commit()
        self.session.refresh(run)
        if not monitor_setting.enabled:
            run.status = "disabled"
            run.finished_at = utc_now()
            run.source = "disabled"
            self.session.add(run)
            self.session.commit()
            self.session.refresh(run)
            return AlertScanResult(
                run=run,
                created_events=[],
                focus_items=[],
                skipped_duplicates=0,
                source=run.source,
                errors=[],
            )

        holdings = self.session.exec(
            select(Holding)
            .where((Holding.user_id == user_id) & (Holding.quantity > 0))
            .order_by(Holding.updated_at.desc())
        ).all()
        watch_items = self.session.exec(
            select(WatchlistItem).where(WatchlistItem.user_id == user_id).order_by(WatchlistItem.id.desc())
        ).all()
        stock_ids = {holding.stock_id for holding in holdings}
        stock_ids.update(item.stock_id for item in watch_items)
        stocks = self.session.exec(
            select(Stock).where((Stock.user_id == user_id) & (Stock.id.in_(list(stock_ids))))
        ).all() if stock_ids else []
        stock_by_id = {stock.id: stock for stock in stocks if stock.id is not None}

        quote_result = _fetch_quotes([stock.ts_code for stock in stocks])
        history_by_stock, history_source, history_errors = _fetch_histories(
            stocks,
            int(settings["history_lookback_days"]),
        )
        features_by_stock = {
            stock.id: _build_features(
                stock,
                quote_result["quotes"].get(stock.ts_code, AlertQuote(source=quote_result["source"])),
                history_by_stock.get(stock.id, []),
                _join_sources(quote_result["source"], history_source),
                [*quote_result["errors"], *history_errors],
            )
            for stock in stocks
            if stock.id is not None
        }

        candidates: list[MonitorCandidate] = []
        for holding in holdings:
            stock = stock_by_id.get(holding.stock_id)
            features = features_by_stock.get(holding.stock_id)
            if stock and features:
                candidates.extend(_evaluate_holding(stock, holding, features, settings))

        holding_stock_ids = {holding.stock_id for holding in holdings}
        watch_item_by_stock_id = {item.stock_id: item for item in watch_items}
        for monitor_type, evaluator in (
            (MONITOR_CONSECUTIVE_MOVE, _evaluate_consecutive_move),
            (MONITOR_NEW_EXTREME, _evaluate_new_extreme),
            (MONITOR_WATCHLIST_NEW_LOW, _evaluate_watchlist_new_low),
        ):
            target_stock_ids = _target_stock_ids(settings, monitor_type, holdings, watch_items)
            for stock_id in target_stock_ids:
                stock = stock_by_id.get(stock_id)
                features = features_by_stock.get(stock_id)
                if stock and features:
                    candidates.extend(
                        evaluator(
                            stock,
                            watch_item_by_stock_id.get(stock_id),
                            features,
                            settings,
                            stock_id in holding_stock_ids,
                        )
                    )

        created_events: list[AlertEvent] = []
        skipped_duplicates = 0
        cooldown_minutes = int(settings["cooldown_minutes"])
        for candidate in candidates:
            if self._is_duplicate(user_id, candidate.fingerprint, cooldown_minutes):
                skipped_duplicates += 1
                continue
            event = _candidate_to_event(user_id, run.id, candidate)
            self.session.add(event)
            created_events.append(event)

        if created_events:
            self.session.commit()
            for event in created_events:
                self.session.refresh(event)
            if send_notifications:
                await self._send_bark_notifications(created_events)

        focus_items = self._refresh_focus_items(user_id, run.id, stocks, candidates, settings)
        focus_count = sum(1 for item in focus_items if item.raw_context.get("is_focus") is True)

        run.status = "completed"
        run.finished_at = utc_now()
        run.checked_stocks = len(stocks)
        run.checked_holdings = len(holdings)
        run.checked_watchlist = len(watch_items)
        run.created_events = len(created_events)
        run.skipped_duplicates = skipped_duplicates
        run.focus_count = focus_count
        run.source = _join_sources(quote_result["source"], history_source)
        run.errors = [*quote_result["errors"], *history_errors]
        self.session.add(run)
        self.session.commit()
        self.session.refresh(run)

        return AlertScanResult(
            run=run,
            created_events=created_events,
            focus_items=focus_items,
            skipped_duplicates=skipped_duplicates,
            source=run.source,
            errors=run.errors,
        )

    def _is_duplicate(self, user_id: int, fingerprint: str, cooldown_minutes: int) -> bool:
        since = utc_now() - timedelta(minutes=cooldown_minutes)
        statement = select(AlertEvent).where(
            (AlertEvent.user_id == user_id)
            & (AlertEvent.fingerprint == fingerprint)
            & (AlertEvent.event_time >= since)
        )
        return self.session.exec(statement).first() is not None

    def _refresh_focus_items(
        self,
        user_id: int,
        run_id: int | None,
        stocks: list[Stock],
        candidates: list[MonitorCandidate],
        settings: dict[str, Any],
    ) -> list[MonitorFocus]:
        threshold = float(settings["focus_score_threshold"])
        grouped: dict[int, list[MonitorCandidate]] = {
            stock.id: []
            for stock in stocks
            if stock.id is not None
        }
        for candidate in candidates:
            if candidate.stock.id is not None:
                grouped.setdefault(candidate.stock.id, []).append(candidate)

        self.session.exec(delete(MonitorFocus).where(MonitorFocus.user_id == user_id))
        focus_items: list[MonitorFocus] = []
        for stock_id, stock_candidates in grouped.items():
            score = _focus_score(stock_candidates) if stock_candidates else 0
            is_focus = score >= threshold
            focus = MonitorFocus(
                user_id=user_id,
                stock_id=stock_id,
                run_id=run_id,
                severity=_focus_severity(score, stock_candidates) if stock_candidates else AlertSeverity.INFO,
                score=score,
                event_count=len(stock_candidates),
                reasons=[candidate.title for candidate in stock_candidates[:5]]
                if stock_candidates
                else ["未触发监控规则"],
                raw_context={
                    "is_focus": is_focus,
                    "focus_score_threshold": threshold,
                    "monitor_types": sorted({candidate.monitor_type for candidate in stock_candidates}),
                    "max_event_score": max((candidate.score for candidate in stock_candidates), default=0),
                    "events": [
                        {
                            "monitor_type": candidate.monitor_type,
                            "fingerprint": candidate.fingerprint,
                            "score": candidate.score,
                            "message": candidate.message,
                        }
                        for candidate in stock_candidates[:8]
                    ],
                },
            )
            self.session.add(focus)
            focus_items.append(focus)
        self.session.commit()
        for focus in focus_items:
            self.session.refresh(focus)
        return sorted(focus_items, key=lambda item: item.score, reverse=True)

    async def _send_bark_notifications(self, events: list[AlertEvent]) -> None:
        notifier = BarkNotifier()
        for event in events:
            try:
                sent = await notifier.send(event.title, event.message)
            except Exception as exc:  # noqa: BLE001 - notification failure should not roll back alert history
                event.raw_context = {**event.raw_context, "bark_error": str(exc)}
            else:
                event.raw_context = {**event.raw_context, "bark_sent": sent}
            self.session.add(event)
        self.session.commit()


def _evaluate_holding(
    stock: Stock,
    holding: Holding,
    features: StockMonitorFeatures,
    settings: dict[str, Any],
) -> list[MonitorCandidate]:
    candidates: list[MonitorCandidate] = []
    if not _rule_enabled(settings, MONITOR_HOLDING_COST_DEVIATION):
        cost_rules_enabled = False
    else:
        cost_rules_enabled = True
    current_price = features.current_price
    if cost_rules_enabled and current_price is not None and holding.average_cost > 0:
        deviation_pct = (current_price - holding.average_cost) / holding.average_cost * 100
        drop_pct = float(settings["holding_cost_drop_pct"])
        rise_pct = float(settings["holding_cost_rise_pct"])
        if deviation_pct <= -drop_pct:
            candidates.append(
                _candidate(
                    stock,
                    MONITOR_HOLDING_COST_DEVIATION,
                    f"drop:{drop_pct:g}",
                    AlertSeverity.CRITICAL if deviation_pct <= -drop_pct * 1.5 else AlertSeverity.WARNING,
                    f"{stock.name} 持仓跌破成本区间",
                    f"当前价 {current_price:.2f} 较成本 {holding.average_cost:.2f} 下跌 {abs(deviation_pct):.2f}%",
                    45 + min(abs(deviation_pct) * 3, 45),
                    {
                        "scope": "holding",
                        "current_price": current_price,
                        "average_cost": holding.average_cost,
                        "deviation_pct": deviation_pct,
                        "threshold_pct": -drop_pct,
                    },
                )
            )
        if deviation_pct >= rise_pct:
            candidates.append(
                _candidate(
                    stock,
                    MONITOR_HOLDING_COST_DEVIATION,
                    f"rise:{rise_pct:g}",
                    AlertSeverity.WATCH if deviation_pct < rise_pct * 1.5 else AlertSeverity.WARNING,
                    f"{stock.name} 持仓盈利扩大",
                    f"当前价 {current_price:.2f} 较成本 {holding.average_cost:.2f} 上涨 {deviation_pct:.2f}%",
                    35 + min(deviation_pct * 2, 45),
                    {
                        "scope": "holding",
                        "current_price": current_price,
                        "average_cost": holding.average_cost,
                        "deviation_pct": deviation_pct,
                        "threshold_pct": rise_pct,
                    },
                )
            )

    return candidates


def _evaluate_consecutive_move(
    stock: Stock,
    item: WatchlistItem | None,
    features: StockMonitorFeatures,
    settings: dict[str, Any],
    is_holding: bool,
) -> list[MonitorCandidate]:
    candidates: list[MonitorCandidate] = []
    if not _rule_enabled(settings, MONITOR_CONSECUTIVE_MOVE):
        return candidates
    consecutive_days = int(settings["consecutive_days"])
    scope = _scope_name(item, is_holding)
    if features.consecutive_down_days >= consecutive_days:
        candidates.append(
            _candidate(
                stock,
                MONITOR_CONSECUTIVE_MOVE,
                f"down:{consecutive_days}d",
                AlertSeverity.WARNING,
                f"{stock.name} 连续下跌",
                f"已连续下跌 {features.consecutive_down_days} 个交易日",
                35 + min(features.consecutive_down_days * 8, 45),
                {"scope": scope, "direction": "down", "days": features.consecutive_down_days},
            )
        )
    if features.consecutive_up_days >= consecutive_days:
        candidates.append(
            _candidate(
                stock,
                MONITOR_CONSECUTIVE_MOVE,
                f"up:{consecutive_days}d",
                AlertSeverity.WATCH,
                f"{stock.name} 连续上涨",
                f"已连续上涨 {features.consecutive_up_days} 个交易日",
                25 + min(features.consecutive_up_days * 7, 40),
                {"scope": scope, "direction": "up", "days": features.consecutive_up_days},
            )
        )
    return candidates


def _evaluate_new_extreme(
    stock: Stock,
    item: WatchlistItem | None,
    features: StockMonitorFeatures,
    settings: dict[str, Any],
    is_holding: bool,
) -> list[MonitorCandidate]:
    candidates: list[MonitorCandidate] = []
    if not _rule_enabled(settings, MONITOR_NEW_EXTREME):
        return candidates
    scope = _scope_name(item, is_holding)
    configured_windows = _int_list(settings["holding_extreme_windows"])
    for window in _dominant_extreme_windows(features.new_high_windows, configured_windows):
        candidates.append(_extreme_candidate(stock, scope, "high", window, AlertSeverity.WATCH))
    for window in _dominant_extreme_windows(features.new_low_windows, configured_windows):
        candidates.append(_extreme_candidate(stock, scope, "low", window, AlertSeverity.WARNING))
    return candidates


def _evaluate_watchlist_new_low(
    stock: Stock,
    item: WatchlistItem | None,
    features: StockMonitorFeatures,
    settings: dict[str, Any],
    is_holding: bool,
) -> list[MonitorCandidate]:
    candidates: list[MonitorCandidate] = []
    if not _rule_enabled(settings, MONITOR_WATCHLIST_NEW_LOW):
        return candidates
    attention_level = item.attention_level.value if item is not None else None
    attention_bonus = {"high": 12, "medium": 5, "low": 0}.get(attention_level or "", 0)
    scope = "holding" if is_holding else "watchlist"
    scope_label = "持仓" if is_holding else "关注池"
    for window in _dominant_extreme_windows(
        features.new_low_windows,
        _int_list(settings["watchlist_new_low_windows"]),
    ):
        months = max(round(window / 21), 1)
        severity = AlertSeverity.WARNING if months >= 3 else AlertSeverity.WATCH
        candidates.append(
            _candidate(
                stock,
                MONITOR_WATCHLIST_NEW_LOW,
                f"{window}d",
                severity,
                f"{stock.name} 创近 {months} 个月新低",
                f"{scope_label}股票出现近 {months} 个月新低，需要复核关注逻辑",
                30 + min(months * 12, 45) + attention_bonus,
                {
                    "scope": scope,
                    "window_days": window,
                    "window_months": months,
                    "attention_level": attention_level,
                    "is_holding": is_holding,
                },
            )
        )
    return candidates


def _dominant_extreme_windows(matched_windows: list[int], configured_windows: list[int]) -> list[int]:
    matched_configured_windows = sorted({window for window in configured_windows if window in matched_windows})
    if not matched_configured_windows:
        return []
    return [matched_configured_windows[-1]]


def _scope_name(item: WatchlistItem | None, is_holding: bool) -> str:
    if is_holding:
        return "holding"
    if item is not None:
        return "watchlist"
    return "stock"


def _candidate(
    stock: Stock,
    monitor_type: str,
    condition_key: str,
    severity: AlertSeverity,
    title: str,
    message: str,
    score: float,
    context: dict[str, Any],
) -> MonitorCandidate:
    return MonitorCandidate(
        stock=stock,
        monitor_type=monitor_type,
        fingerprint=f"{stock.id}:{monitor_type}:{condition_key}",
        severity=severity,
        title=title,
        message=message,
        score=round(score, 2),
        context={"monitor_type": monitor_type, **context},
    )


def _extreme_candidate(stock: Stock, scope: str, direction: str, window: int, severity: AlertSeverity) -> MonitorCandidate:
    label = _window_label(window)
    title = f"{stock.name} 创近 {label}新{'高' if direction == 'high' else '低'}"
    message = f"{'持仓' if scope == 'holding' else '关注池'}股票出现近 {label}新{'高' if direction == 'high' else '低'}"
    score = 28 + min(window / 2, 45)
    if direction == "low":
        score += 8
    return _candidate(
        stock,
        MONITOR_NEW_EXTREME,
        f"{scope}:{direction}:{window}d",
        severity,
        title,
        message,
        score,
        {"scope": scope, "direction": direction, "window_days": window, "window_label": label},
    )


def _candidate_to_event(user_id: int, run_id: int | None, candidate: MonitorCandidate) -> AlertEvent:
    return AlertEvent(
        user_id=user_id,
        stock_id=candidate.stock.id,
        run_id=run_id,
        monitor_type=candidate.monitor_type,
        fingerprint=candidate.fingerprint,
        severity=candidate.severity,
        title=candidate.title,
        message=candidate.message,
        score=candidate.score,
        raw_context=candidate.context,
    )


def _build_features(
    stock: Stock,
    quote: AlertQuote,
    history: list[KlinePoint],
    source: str,
    errors: list[dict[str, str]],
) -> StockMonitorFeatures:
    current_price = quote.price if quote.price is not None else (history[-1].close if history else None)
    return StockMonitorFeatures(
        stock=stock,
        quote=quote,
        history=history,
        current_price=current_price,
        consecutive_up_days=_consecutive_days(history, "up"),
        consecutive_down_days=_consecutive_days(history, "down"),
        new_high_windows=_new_extreme_windows(history, "high"),
        new_low_windows=_new_extreme_windows(history, "low"),
        source=source,
        errors=errors,
    )


def _consecutive_days(history: list[KlinePoint], direction: str) -> int:
    if len(history) < 2:
        return 0
    count = 0
    for index in range(len(history) - 1, 0, -1):
        current = history[index].close
        previous = history[index - 1].close
        if direction == "up" and current > previous:
            count += 1
            continue
        if direction == "down" and current < previous:
            count += 1
            continue
        break
    return count


def _new_extreme_windows(history: list[KlinePoint], direction: str) -> list[int]:
    if not history:
        return []
    matched: list[int] = []
    latest = history[-1]
    for window in (5, 10, 20, 21, 63, 126):
        points = history[-window:]
        if len(points) < min(window, 3):
            continue
        if direction == "high" and latest.high >= max(point.high for point in points):
            matched.append(window)
        if direction == "low" and latest.low <= min(point.low for point in points):
            matched.append(window)
    return matched


def _fetch_quotes(ts_codes: list[str]) -> dict[str, Any]:
    if not ts_codes:
        return {"source": "unavailable", "quotes": {}, "errors": []}
    try:
        result = provider_manager.call("get_realtime_quotes", ts_codes)
    except Exception as exc:  # noqa: BLE001
        return {"source": "unavailable", "quotes": {}, "errors": [{"source": "realtime", "error": str(exc)}]}

    quotes: dict[str, AlertQuote] = {}
    for record in result["data"]:
        ts_code = _record_ts_code(record)
        symbol = _record_symbol(record)
        quote = AlertQuote(
            price=_first_float(record, "最新价", "price", "close"),
            change_percent=_first_float(record, "涨跌幅", "pct_chg", "change_percent"),
            source=result["source"],
            raw=record,
        )
        if ts_code:
            quotes[ts_code] = quote
        if symbol:
            for requested in ts_codes:
                if requested.split(".", 1)[0] == symbol:
                    quotes[requested] = quote
    return {"source": result["source"], "quotes": quotes, "errors": result["errors"]}


def _fetch_histories(stocks: list[Stock], lookback_days: int) -> tuple[dict[int, list[KlinePoint]], str, list[dict[str, str]]]:
    today = date.today()
    start_date = today - timedelta(days=lookback_days)
    histories: dict[int, list[KlinePoint]] = {}
    sources: list[str] = []
    errors: list[dict[str, str]] = []
    for stock in stocks:
        if stock.id is None:
            continue
        try:
            result = provider_manager.call("get_daily_quotes", stock.ts_code, start_date=start_date, end_date=today)
        except Exception as exc:  # noqa: BLE001
            errors.append({"source": "daily_quotes", "error": f"{stock.ts_code}: {exc}"})
            continue
        sources.append(result["source"])
        errors.extend(result["errors"])
        histories[stock.id] = _normalize_kline_records(result["data"])
    return histories, _join_sources(*sources), errors


def _normalize_kline_records(records: list[dict[str, Any]]) -> list[KlinePoint]:
    points: list[KlinePoint] = []
    for record in records:
        trade_date = _parse_date(record.get("trade_date") or record.get("日期") or record.get("date"))
        high = _to_float(record.get("high") or record.get("最高"))
        low = _to_float(record.get("low") or record.get("最低"))
        close = _to_float(record.get("close") or record.get("收盘"))
        if trade_date is None or high is None or low is None or close is None:
            continue
        points.append(
            KlinePoint(
                trade_date=trade_date,
                high=high,
                low=low,
                close=close,
                pct_chg=_to_float(record.get("pct_chg") or record.get("涨跌幅")),
            )
        )
    return sorted(points, key=lambda item: item.trade_date)


def _get_or_create_setting(session: Session, user_id: int) -> MonitorSetting:
    setting = session.exec(select(MonitorSetting).where(MonitorSetting.user_id == user_id)).first()
    if setting is not None:
        return setting
    setting = MonitorSetting(user_id=user_id, enabled=True, settings=DEFAULT_MONITOR_SETTINGS.copy())
    session.add(setting)
    session.commit()
    session.refresh(setting)
    return setting


def _merge_settings(setting: MonitorSetting) -> dict[str, Any]:
    settings = {**DEFAULT_MONITOR_SETTINGS, **(setting.settings or {})}
    settings["enabled_rules"] = {
        **DEFAULT_MONITOR_SETTINGS["enabled_rules"],
        **(settings.get("enabled_rules") if isinstance(settings.get("enabled_rules"), dict) else {}),
    }
    settings["rule_target_groups"] = {
        **DEFAULT_MONITOR_SETTINGS["rule_target_groups"],
        **(settings.get("rule_target_groups") if isinstance(settings.get("rule_target_groups"), dict) else {}),
    }
    return settings


def _rule_enabled(settings: dict[str, Any], monitor_type: str) -> bool:
    enabled_rules = settings.get("enabled_rules")
    if not isinstance(enabled_rules, dict):
        return True
    return bool(enabled_rules.get(monitor_type, True))


def _target_stock_ids(
    settings: dict[str, Any],
    monitor_type: str,
    holdings: list[Holding],
    watch_items: list[WatchlistItem],
) -> set[int]:
    groups = _target_groups(settings, monitor_type)
    holding_ids = {holding.stock_id for holding in holdings}
    watchlist_ids = {item.stock_id for item in watch_items}
    high_ids = {
        item.stock_id
        for item in watch_items
        if item.attention_level.value == "high"
    }
    medium_high_ids = {
        item.stock_id
        for item in watch_items
        if item.attention_level.value in {"medium", "high"}
    }
    selected: set[int] = set()
    if TARGET_GROUP_HOLDING in groups:
        selected.update(holding_ids)
    if TARGET_GROUP_ALL_WATCHLIST in groups:
        selected.update(watchlist_ids)
    if TARGET_GROUP_HIGH_ATTENTION in groups:
        selected.update(high_ids)
    if TARGET_GROUP_MEDIUM_HIGH_ATTENTION in groups:
        selected.update(medium_high_ids)
    return selected


def _target_groups(settings: dict[str, Any], monitor_type: str) -> list[str]:
    target_groups = settings.get("rule_target_groups")
    if not isinstance(target_groups, dict):
        return list(DEFAULT_MONITOR_SETTINGS["rule_target_groups"].get(monitor_type, []))
    groups = target_groups.get(monitor_type)
    if not isinstance(groups, list):
        return list(DEFAULT_MONITOR_SETTINGS["rule_target_groups"].get(monitor_type, []))
    return [str(group) for group in groups]


def _focus_score(candidates: list[MonitorCandidate]) -> float:
    max_score = max(candidate.score for candidate in candidates)
    event_count_bonus = min(len(candidates) * 8, 30)
    critical_bonus = 12 if any(candidate.severity == AlertSeverity.CRITICAL for candidate in candidates) else 0
    warning_bonus = 6 if any(candidate.severity == AlertSeverity.WARNING for candidate in candidates) else 0
    return round(min(max_score + event_count_bonus + critical_bonus + warning_bonus, 100), 2)


def _focus_severity(score: float, candidates: list[MonitorCandidate]) -> AlertSeverity:
    if score >= 85 or any(candidate.severity == AlertSeverity.CRITICAL for candidate in candidates):
        return AlertSeverity.CRITICAL
    if score >= 65 or any(candidate.severity == AlertSeverity.WARNING for candidate in candidates):
        return AlertSeverity.WARNING
    return AlertSeverity.WATCH


def _window_label(window: int) -> str:
    if window in {5, 10, 20}:
        return {5: "一周", 10: "两周", 20: "四周"}[window]
    months = max(round(window / 21), 1)
    return f"{months} 个月"


def _int_list(value: Any) -> list[int]:
    if not isinstance(value, list):
        return []
    result: list[int] = []
    for item in value:
        try:
            result.append(int(item))
        except (TypeError, ValueError):
            continue
    return result


def _join_sources(*sources: str | None) -> str:
    unique = [source for source in dict.fromkeys(sources) if source]
    return "+".join(unique) if unique else "unavailable"


def _record_symbol(record: dict[str, Any]) -> str:
    value = record.get("symbol") or record.get("code") or record.get("代码")
    return str(value).strip().zfill(6) if value is not None else ""


def _record_ts_code(record: dict[str, Any]) -> str:
    value = record.get("ts_code")
    return str(value).strip().upper() if value else ""


def _first_float(record: dict[str, Any] | None, *keys: str) -> float | None:
    if not record:
        return None
    for key in keys:
        value = _to_float(record.get(key))
        if value is not None:
            return value
    return None


def _to_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_date(value: Any) -> date | None:
    if isinstance(value, date):
        return value
    if value in (None, ""):
        return None
    text = str(value).strip()
    for fmt in ("%Y%m%d", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            from datetime import datetime

            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None
