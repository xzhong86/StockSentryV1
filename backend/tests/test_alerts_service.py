import pytest

from app.alerts.service import AlertEvaluator, AlertQuote
from app.models import AlertRule, BrokerStrategy, Stock
from app.models.enums import AlertSeverity, Market, StrategyStatus, StrategyType


def test_price_above_rule_creates_warning_event():
    stock = Stock(id=1, user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
    rule = AlertRule(id=2, user_id=1, stock_id=1, rule_type="price_above", threshold=12.5)

    event = AlertEvaluator().evaluate_rule(rule, stock, AlertQuote(price=12.8, source="test"))

    assert event is not None
    assert event.user_id == 1
    assert event.stock_id == 1
    assert event.rule_id == 2
    assert event.severity == AlertSeverity.WARNING
    assert event.raw_context["current_price"] == 12.8


def test_strategy_distance_creates_watch_event_when_price_is_near_target():
    stock = Stock(id=1, user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
    strategy = BrokerStrategy(
        id=3,
        user_id=1,
        stock_id=1,
        strategy_type=StrategyType.BUY_CONDITION,
        status=StrategyStatus.ACTIVE,
        trigger_price=10,
    )

    event = AlertEvaluator().evaluate_strategy_distance(strategy, stock, AlertQuote(price=10.05), threshold_pct=1)

    assert event is not None
    assert event.severity == AlertSeverity.WATCH
    assert event.raw_context["distance_pct"] == pytest.approx(0.5)
