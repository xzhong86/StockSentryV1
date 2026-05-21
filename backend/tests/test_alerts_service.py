from datetime import date, timedelta

from app.alerts.service import (
    AlertQuote,
    KlinePoint,
    MONITOR_CONSECUTIVE_MOVE,
    MONITOR_HOLDING_COST_DEVIATION,
    MONITOR_WATCHLIST_NEW_LOW,
    StockMonitorFeatures,
    _build_features,
    _evaluate_consecutive_move,
    _evaluate_holding,
    _evaluate_watchlist_new_low,
    _target_stock_ids,
)
from app.models import Holding, Stock, WatchlistItem
from app.models.enums import AlertSeverity, AttentionLevel, Market


def test_holding_cost_drop_creates_fingerprint_candidate():
    stock = Stock(id=1, user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
    holding = Holding(id=2, user_id=1, stock_id=1, quantity=100, average_cost=12)
    features = StockMonitorFeatures(stock=stock, quote=AlertQuote(price=10.8), history=[], current_price=10.8)

    candidates = _evaluate_holding(stock, holding, features, {"holding_cost_drop_pct": 8, "holding_cost_rise_pct": 12, "consecutive_days": 3, "holding_extreme_windows": []})

    assert candidates
    assert candidates[0].monitor_type == MONITOR_HOLDING_COST_DEVIATION
    assert candidates[0].severity == AlertSeverity.WARNING
    assert candidates[0].fingerprint == "1:holding_cost_deviation:drop:8"


def test_disabled_builtin_rule_does_not_create_candidate():
    stock = Stock(id=1, user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
    holding = Holding(id=2, user_id=1, stock_id=1, quantity=100, average_cost=12)
    features = StockMonitorFeatures(stock=stock, quote=AlertQuote(price=10.8), history=[], current_price=10.8)

    candidates = _evaluate_holding(
        stock,
        holding,
        features,
        {
            "holding_cost_drop_pct": 8,
            "holding_cost_rise_pct": 12,
            "consecutive_days": 3,
            "holding_extreme_windows": [],
            "enabled_rules": {MONITOR_HOLDING_COST_DEVIATION: False},
        },
    )

    assert candidates == []


def test_consecutive_down_days_creates_holding_candidate():
    stock = Stock(id=1, user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
    history = _history([13, 12.5, 12, 11.5])
    features = _build_features(stock, AlertQuote(price=11.5), history, "test", [])

    candidates = _evaluate_consecutive_move(stock, None, features, {"consecutive_days": 3}, is_holding=True)

    assert any(candidate.monitor_type == MONITOR_CONSECUTIVE_MOVE for candidate in candidates)


def test_watchlist_new_low_creates_attention_weighted_candidate():
    stock = Stock(id=1, user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
    item = WatchlistItem(id=3, user_id=1, stock_id=1, attention_level=AttentionLevel.HIGH)
    history = _history([12, 11.8, 11.6, 11.4, 11.2, 11.0])
    features = _build_features(stock, AlertQuote(price=11), history, "test", [])

    candidates = _evaluate_watchlist_new_low(stock, item, features, {"watchlist_new_low_windows": [5]}, is_holding=False)

    assert candidates
    assert candidates[0].monitor_type == MONITOR_WATCHLIST_NEW_LOW
    assert candidates[0].score > 40


def test_target_stock_ids_respects_medium_high_attention_group():
    holdings = [Holding(id=1, user_id=1, stock_id=10, quantity=100, average_cost=8)]
    watch_items = [
        WatchlistItem(id=2, user_id=1, stock_id=20, attention_level=AttentionLevel.LOW),
        WatchlistItem(id=3, user_id=1, stock_id=30, attention_level=AttentionLevel.MEDIUM),
        WatchlistItem(id=4, user_id=1, stock_id=40, attention_level=AttentionLevel.HIGH),
    ]

    stock_ids = _target_stock_ids(
        {"rule_target_groups": {MONITOR_WATCHLIST_NEW_LOW: ["medium_high_attention"]}},
        MONITOR_WATCHLIST_NEW_LOW,
        holdings,
        watch_items,
    )

    assert stock_ids == {30, 40}


def test_target_stock_ids_can_include_holding_group_for_non_holding_rule():
    holdings = [Holding(id=1, user_id=1, stock_id=10, quantity=100, average_cost=8)]
    watch_items = [WatchlistItem(id=2, user_id=1, stock_id=20, attention_level=AttentionLevel.HIGH)]

    stock_ids = _target_stock_ids(
        {"rule_target_groups": {MONITOR_WATCHLIST_NEW_LOW: ["holding", "high_attention"]}},
        MONITOR_WATCHLIST_NEW_LOW,
        holdings,
        watch_items,
    )

    assert stock_ids == {10, 20}


def _history(closes: list[float]) -> list[KlinePoint]:
    start = date(2026, 1, 1)
    return [
        KlinePoint(
            trade_date=start + timedelta(days=index),
            high=close + 0.1,
            low=close - 0.1,
            close=close,
        )
        for index, close in enumerate(closes)
    ]
