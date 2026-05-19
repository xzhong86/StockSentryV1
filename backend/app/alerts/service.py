from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlmodel import Session, select

from app.models import AlertEvent, AlertRule, BrokerStrategy, Stock
from app.models.base import utc_now
from app.models.enums import AlertSeverity, StrategyStatus
from app.notifications.bark import BarkNotifier
from app.providers.manager import provider_manager


PRICE_ABOVE = "price_above"
PRICE_BELOW = "price_below"
PERCENT_CHANGE_ABS = "percent_change_abs"
STRATEGY_DISTANCE = "strategy_distance"

DEFAULT_COOLDOWN_MINUTES = 240
DEFAULT_STRATEGY_DISTANCE_PCT = 1.0


@dataclass
class AlertQuote:
    price: float | None = None
    change_percent: float | None = None
    source: str = "unavailable"
    raw: dict[str, Any] | None = None


@dataclass
class AlertScanResult:
    checked_rules: int
    checked_strategies: int
    created_events: list[AlertEvent]
    skipped_duplicates: int
    source: str
    errors: list[dict[str, str]]


class AlertEvaluator:
    def evaluate_rule(self, rule: AlertRule, stock: Stock, quote: AlertQuote) -> AlertEvent | None:
        if not rule.enabled:
            return None

        if rule.rule_type == PRICE_ABOVE:
            target = _rule_threshold(rule, "target_price")
            if target is None or quote.price is None or quote.price < target:
                return None
            return _build_event(
                rule,
                stock,
                AlertSeverity.WARNING,
                f"{stock.name} 突破价格上限",
                f"当前价 {quote.price:.2f} 已高于提醒价 {target:.2f}",
                quote,
                {"target_price": target},
            )

        if rule.rule_type == PRICE_BELOW:
            target = _rule_threshold(rule, "target_price")
            if target is None or quote.price is None or quote.price > target:
                return None
            return _build_event(
                rule,
                stock,
                AlertSeverity.WARNING,
                f"{stock.name} 跌破价格下限",
                f"当前价 {quote.price:.2f} 已低于提醒价 {target:.2f}",
                quote,
                {"target_price": target},
            )

        if rule.rule_type == PERCENT_CHANGE_ABS:
            threshold = _rule_threshold(rule, "change_percent")
            if threshold is None or quote.change_percent is None or abs(quote.change_percent) < threshold:
                return None
            severity = AlertSeverity.CRITICAL if abs(quote.change_percent) >= max(threshold * 2, 7) else AlertSeverity.WARNING
            direction = "上涨" if quote.change_percent >= 0 else "下跌"
            return _build_event(
                rule,
                stock,
                severity,
                f"{stock.name} 日内{direction}异动",
                f"当前涨跌幅 {quote.change_percent:.2f}% 已超过阈值 {threshold:.2f}%",
                quote,
                {"threshold_pct": threshold},
            )

        return None

    def evaluate_strategy_distance(
        self,
        strategy: BrokerStrategy,
        stock: Stock,
        quote: AlertQuote,
        threshold_pct: float = DEFAULT_STRATEGY_DISTANCE_PCT,
    ) -> AlertEvent | None:
        if strategy.status != StrategyStatus.ACTIVE or quote.price is None:
            return None

        target = strategy.trigger_price or strategy.upper_price or strategy.lower_price
        if not target:
            return None

        distance_pct = abs(quote.price - target) / target * 100
        if distance_pct > threshold_pct:
            return None

        return AlertEvent(
            user_id=strategy.user_id,
            stock_id=strategy.stock_id,
            severity=AlertSeverity.WATCH,
            title=f"{stock.name} 接近券商策略触发价",
            message=f"当前价 {quote.price:.2f} 距离策略价格 {target:.2f} 约 {distance_pct:.2f}%",
            raw_context={
                "type": STRATEGY_DISTANCE,
                "strategy_id": strategy.id,
                "strategy_type": strategy.strategy_type.value,
                "current_price": quote.price,
                "target_price": target,
                "distance_pct": distance_pct,
                "threshold_pct": threshold_pct,
                "quote_source": quote.source,
            },
        )


class AlertMonitor:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.evaluator = AlertEvaluator()

    async def scan_user(self, user_id: int, send_notifications: bool = True) -> AlertScanResult:
        rules = self.session.exec(
            select(AlertRule)
            .where((AlertRule.user_id == user_id) & (AlertRule.enabled == True))  # noqa: E712
            .order_by(AlertRule.id.desc())
        ).all()
        strategies = self.session.exec(
            select(BrokerStrategy)
            .where((BrokerStrategy.user_id == user_id) & (BrokerStrategy.status == StrategyStatus.ACTIVE))
            .order_by(BrokerStrategy.id.desc())
        ).all()

        stock_ids = {rule.stock_id for rule in rules if rule.stock_id is not None}
        stock_ids.update(strategy.stock_id for strategy in strategies)
        stocks = self.session.exec(
            select(Stock).where((Stock.user_id == user_id) & (Stock.id.in_(list(stock_ids))))
        ).all() if stock_ids else []
        stock_by_id = {stock.id: stock for stock in stocks if stock.id is not None}

        quote_result = _fetch_quotes([stock.ts_code for stock in stocks])
        quotes = quote_result["quotes"]
        created_events: list[AlertEvent] = []
        skipped_duplicates = 0

        for rule in rules:
            if rule.stock_id is None:
                continue
            stock = stock_by_id.get(rule.stock_id)
            if stock is None:
                continue
            event = self.evaluator.evaluate_rule(rule, stock, quotes.get(stock.ts_code, AlertQuote(source=quote_result["source"])))
            if event is None:
                continue
            if self._is_duplicate(event, _cooldown_minutes(rule)):
                skipped_duplicates += 1
                continue
            self.session.add(event)
            created_events.append(event)

        strategy_threshold_pct = _global_strategy_threshold(rules)
        for strategy in strategies:
            stock = stock_by_id.get(strategy.stock_id)
            if stock is None:
                continue
            event = self.evaluator.evaluate_strategy_distance(
                strategy,
                stock,
                quotes.get(stock.ts_code, AlertQuote(source=quote_result["source"])),
                strategy_threshold_pct,
            )
            if event is None:
                continue
            if self._is_duplicate(event, DEFAULT_COOLDOWN_MINUTES):
                skipped_duplicates += 1
                continue
            self.session.add(event)
            created_events.append(event)

        if created_events:
            self.session.commit()
            for event in created_events:
                self.session.refresh(event)
            if send_notifications:
                await self._send_bark_notifications(created_events)

        return AlertScanResult(
            checked_rules=len(rules),
            checked_strategies=len(strategies),
            created_events=created_events,
            skipped_duplicates=skipped_duplicates,
            source=quote_result["source"],
            errors=quote_result["errors"],
        )

    def _is_duplicate(self, event: AlertEvent, cooldown_minutes: int) -> bool:
        since = utc_now() - timedelta(minutes=cooldown_minutes)
        statement = select(AlertEvent).where(
            (AlertEvent.user_id == event.user_id)
            & (AlertEvent.stock_id == event.stock_id)
            & (AlertEvent.title == event.title)
            & (AlertEvent.event_time >= since)
        )
        if event.rule_id is None:
            statement = statement.where(AlertEvent.rule_id == None)  # noqa: E711
        else:
            statement = statement.where(AlertEvent.rule_id == event.rule_id)
        return self.session.exec(statement).first() is not None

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


def _fetch_quotes(ts_codes: list[str]) -> dict[str, Any]:
    if not ts_codes:
        return {"source": "unavailable", "quotes": {}, "errors": []}
    try:
        result = provider_manager.call("get_realtime_quotes", ts_codes)
    except Exception as exc:  # noqa: BLE001 - scan should still report provider errors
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


def _build_event(
    rule: AlertRule,
    stock: Stock,
    severity: AlertSeverity,
    title: str,
    message: str,
    quote: AlertQuote,
    context: dict[str, Any],
) -> AlertEvent:
    return AlertEvent(
        user_id=rule.user_id,
        stock_id=stock.id,
        rule_id=rule.id,
        severity=severity,
        title=title,
        message=message,
        raw_context={
            "type": rule.rule_type,
            "current_price": quote.price,
            "change_percent": quote.change_percent,
            "quote_source": quote.source,
            **context,
        },
    )


def _rule_threshold(rule: AlertRule, param_key: str) -> float | None:
    value = rule.threshold if rule.threshold is not None else rule.params.get(param_key)
    return _to_float(value)


def _cooldown_minutes(rule: AlertRule) -> int:
    value = _to_float(rule.params.get("cooldown_minutes"))
    return max(int(value), 1) if value is not None else DEFAULT_COOLDOWN_MINUTES


def _global_strategy_threshold(rules: list[AlertRule]) -> float:
    for rule in rules:
        if rule.rule_type == STRATEGY_DISTANCE:
            threshold = _rule_threshold(rule, "threshold_pct")
            if threshold is not None:
                return threshold
    return DEFAULT_STRATEGY_DISTANCE_PCT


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
