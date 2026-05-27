import asyncio
from datetime import date, timedelta

from sqlmodel import Session, SQLModel, create_engine, select

from app.monitor.rules import (
    AlertQuote,
    KlinePoint,
    MONITOR_CONSECUTIVE_MOVE,
    MONITOR_HOLDING_COST_DEVIATION,
    MONITOR_MULTI_MONTH_NEW_LOW,
    MONITOR_NEAR_52_WEEK_EXTREME,
    MONITOR_NEW_EXTREME,
    MonitorCandidate,
    StockMonitorFeatures,
    _build_features,
    _evaluate_consecutive_move,
    _evaluate_holding,
    _evaluate_multi_month_new_low,
    _evaluate_near_52_week_extreme,
    _evaluate_new_extreme,
    _target_stock_ids,
)
from app.monitor.service import MonitorService, _focus_alert_events
from app.models import AlertEvent, Holding, MonitorFocus, MonitorScanSnapshot, MonitorSetting, Stock, WatchlistItem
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
    assert candidates[0].context["score_breakdown"]["total"] == candidates[0].score
    assert candidates[0].context["score_breakdown"]["components"][0]["key"] == "deviation_score"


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


def test_multi_month_new_low_creates_attention_weighted_candidate():
    stock = Stock(id=1, user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
    item = WatchlistItem(id=3, user_id=1, stock_id=1, attention_level=AttentionLevel.HIGH)
    history = _history_from(date(2026, 3, 1), [12 - index * 0.02 for index in range(83)])
    features = _build_features(stock, AlertQuote(price=11), history, "test", [])

    candidates = _evaluate_multi_month_new_low(
        stock,
        item,
        features,
        {"multi_month_new_low_windows": [2]},
        is_holding=False,
    )

    assert candidates
    assert candidates[0].monitor_type == MONITOR_MULTI_MONTH_NEW_LOW
    assert candidates[0].score > 40
    assert candidates[0].fingerprint == "1:multi_month_new_low:2m"
    assert candidates[0].context["window_months"] == 2


def test_new_extreme_keeps_only_longest_matched_window_per_direction():
    stock = Stock(id=1, user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
    history = _history(list(range(30, 0, -1)))
    features = _build_features(stock, AlertQuote(price=1), history, "test", [])

    candidates = _evaluate_new_extreme(
        stock,
        None,
        features,
        {"holding_extreme_windows": [5, 10, 20]},
        is_holding=True,
    )

    assert len(candidates) == 1
    assert candidates[0].monitor_type == MONITOR_NEW_EXTREME
    assert candidates[0].fingerprint == "1:new_extreme:holding:low:20d"


def test_multi_month_new_low_keeps_only_longest_matched_window():
    stock = Stock(id=1, user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
    item = WatchlistItem(id=3, user_id=1, stock_id=1, attention_level=AttentionLevel.HIGH)
    history = _history_from(date(2025, 10, 1), [220 - index * 0.5 for index in range(234)])
    features = _build_features(stock, AlertQuote(price=1), history, "test", [])

    candidates = _evaluate_multi_month_new_low(
        stock,
        item,
        features,
        {"multi_month_new_low_windows": [2, 4, 6]},
        is_holding=False,
    )

    assert len(candidates) == 1
    assert candidates[0].monitor_type == MONITOR_MULTI_MONTH_NEW_LOW
    assert candidates[0].fingerprint == "1:multi_month_new_low:6m"


def test_multi_month_new_low_uses_calendar_month_window():
    stock = Stock(id=1, user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
    item = WatchlistItem(id=3, user_id=1, stock_id=1, attention_level=AttentionLevel.MEDIUM)
    history = [
        KlinePoint(trade_date=date(2026, 1, 15), high=11.2, low=10.8, close=11.0),
        KlinePoint(trade_date=date(2026, 2, 1), high=10.2, low=8.8, close=9.0),
        KlinePoint(trade_date=date(2026, 3, 25), high=11.2, low=10.8, close=11.0),
        KlinePoint(trade_date=date(2026, 4, 10), high=11.0, low=10.6, close=10.8),
        KlinePoint(trade_date=date(2026, 5, 22), high=10.5, low=9.7, close=9.9),
    ]
    features = _build_features(stock, AlertQuote(price=9.9), history, "test", [])

    candidates = _evaluate_multi_month_new_low(
        stock,
        item,
        features,
        {"multi_month_new_low_windows": [2, 4, 6]},
        is_holding=False,
    )

    assert len(candidates) == 1
    assert candidates[0].fingerprint == "1:multi_month_new_low:2m"


def test_near_52_week_low_uses_tightest_matched_threshold():
    stock = Stock(id=1, user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
    item = WatchlistItem(id=3, user_id=1, stock_id=1, attention_level=AttentionLevel.HIGH)
    history = [
        KlinePoint(trade_date=date(2025, 6, 1), high=14.0, low=10.0, close=11.0),
        KlinePoint(trade_date=date(2026, 5, 22), high=11.0, low=10.4, close=10.5),
    ]
    features = _build_features(stock, AlertQuote(price=10.4), history, "test", [])

    candidates = _evaluate_near_52_week_extreme(
        stock,
        item,
        features,
        {"near_52_week_extreme_thresholds": [3, 5, 7]},
        is_holding=False,
    )

    assert len(candidates) == 1
    assert candidates[0].monitor_type == MONITOR_NEAR_52_WEEK_EXTREME
    assert candidates[0].severity == AlertSeverity.WARNING
    assert candidates[0].fingerprint == "1:near_52_week_extreme:watchlist:low:5pct"
    assert candidates[0].context["threshold_pct"] == 5
    assert candidates[0].context["fifty_two_week_low"] == 10.0


def test_near_52_week_high_creates_warning_at_three_percent():
    stock = Stock(id=1, user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
    history = [
        KlinePoint(trade_date=date(2025, 6, 1), high=20.0, low=12.0, close=18.0),
        KlinePoint(trade_date=date(2026, 5, 22), high=19.6, low=18.8, close=19.5),
    ]
    features = _build_features(stock, AlertQuote(price=19.5), history, "test", [])

    candidates = _evaluate_near_52_week_extreme(
        stock,
        None,
        features,
        {"near_52_week_extreme_thresholds": [3, 5, 7]},
        is_holding=True,
    )

    assert len(candidates) == 1
    assert candidates[0].monitor_type == MONITOR_NEAR_52_WEEK_EXTREME
    assert candidates[0].severity == AlertSeverity.WARNING
    assert candidates[0].fingerprint == "1:near_52_week_extreme:holding:high:3pct"
    assert candidates[0].context["fifty_two_week_high"] == 20.0


def test_target_stock_ids_respects_medium_high_attention_group():
    holdings = [Holding(id=1, user_id=1, stock_id=10, quantity=100, average_cost=8)]
    watch_items = [
        WatchlistItem(id=2, user_id=1, stock_id=20, attention_level=AttentionLevel.LOW),
        WatchlistItem(id=3, user_id=1, stock_id=30, attention_level=AttentionLevel.MEDIUM),
        WatchlistItem(id=4, user_id=1, stock_id=40, attention_level=AttentionLevel.HIGH),
    ]

    stock_ids = _target_stock_ids(
        {"rule_target_groups": {MONITOR_NEAR_52_WEEK_EXTREME: ["medium_high_attention"]}},
        MONITOR_NEAR_52_WEEK_EXTREME,
        holdings,
        watch_items,
    )

    assert stock_ids == {30, 40}


def test_target_stock_ids_can_include_holding_group_for_non_holding_rule():
    holdings = [Holding(id=1, user_id=1, stock_id=10, quantity=100, average_cost=8)]
    watch_items = [WatchlistItem(id=2, user_id=1, stock_id=20, attention_level=AttentionLevel.HIGH)]

    stock_ids = _target_stock_ids(
        {"rule_target_groups": {MONITOR_MULTI_MONTH_NEW_LOW: ["holding", "high_attention"]}},
        MONITOR_MULTI_MONTH_NEW_LOW,
        holdings,
        watch_items,
    )

    assert stock_ids == {10, 20}


def test_refresh_focus_items_keeps_scanned_stocks_without_candidates(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'monitor.sqlite3'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        stock = Stock(user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
        session.add(stock)
        session.commit()
        session.refresh(stock)

        items = MonitorService(session)._refresh_focus_items(
            user_id=1,
            run_id=1,
            stocks=[stock],
            candidates=[],
            settings={"focus_score_threshold": 55},
        )

        stored_items = session.exec(select(MonitorFocus)).all()

    assert len(items) == 1
    assert len(stored_items) == 1
    assert items[0].score == 0
    assert items[0].event_count == 0
    assert items[0].raw_context["is_focus"] is False
    assert items[0].reasons == ["未触发监控规则"]


def test_refresh_focus_items_applies_holding_score_multiplier(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'monitor.sqlite3'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        stock = Stock(user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
        session.add(stock)
        session.commit()
        session.refresh(stock)
        holding = Holding(user_id=1, stock_id=stock.id, quantity=100, average_cost=8)

        items = MonitorService(session)._refresh_focus_items(
            user_id=1,
            run_id=1,
            stocks=[stock],
            candidates=[_candidate_for_stock(stock, score=50)],
            settings={"focus_score_threshold": 55, "focus_score_multipliers": {"holding": 1.0}},
            holdings=[holding],
            watch_items=[],
        )

    assert items[0].score == 40.6
    assert items[0].raw_context["score_multiplier"]["key"] == "holding"
    assert items[0].raw_context["price_anchor_multiplier"]["key"] == "default"
    assert items[0].raw_context["price_anchor_multiplier"]["multiplier"] == 0.7
    assert items[0].raw_context["score_breakdown"]["raw_score"] == 58
    assert items[0].raw_context["score_breakdown"]["attention_multiplier"] == 1.0
    assert items[0].raw_context["score_breakdown"]["price_anchor_multiplier"] == 0.7


def test_refresh_focus_items_applies_attention_level_score_multiplier(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'monitor.sqlite3'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        stock = Stock(user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
        session.add(stock)
        session.commit()
        session.refresh(stock)
        item = WatchlistItem(user_id=1, stock_id=stock.id, attention_level=AttentionLevel.HIGH)

        items = MonitorService(session)._refresh_focus_items(
            user_id=1,
            run_id=1,
            stocks=[stock],
            candidates=[_candidate_for_stock(stock, score=50)],
            settings={"focus_score_threshold": 55, "focus_score_multipliers": {"high": 0.9}},
            holdings=[],
            watch_items=[item],
        )

    assert items[0].score == 36.54
    assert items[0].raw_context["is_focus"] is False
    assert items[0].raw_context["score_multiplier"]["key"] == "high"
    assert items[0].raw_context["score_breakdown"]["raw_score"] == 58
    assert items[0].raw_context["score_breakdown"]["adjusted_score"] == 36.54


def test_refresh_focus_items_applies_price_anchor_multiplier(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'monitor.sqlite3'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        stock = Stock(user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
        session.add(stock)
        session.commit()
        session.refresh(stock)
        item = WatchlistItem(user_id=1, stock_id=stock.id, attention_level=AttentionLevel.MEDIUM, price_anchor=10)
        features = StockMonitorFeatures(stock=stock, quote=AlertQuote(price=10.5), history=[], current_price=10.5)

        items = MonitorService(session)._refresh_focus_items(
            user_id=1,
            run_id=1,
            stocks=[stock],
            candidates=[_candidate_for_stock(stock, score=50)],
            settings={"focus_score_threshold": 55, "focus_score_multipliers": {"medium": 1.0}},
            holdings=[],
            watch_items=[item],
            features_by_stock={stock.id: features},
        )

    assert items[0].score == 52.2
    assert items[0].raw_context["price_anchor_multiplier"]["key"] == "anchor_range_2"
    assert items[0].raw_context["price_anchor_multiplier"]["multiplier"] == 0.9
    assert items[0].raw_context["score_breakdown"]["combined_multiplier"] == 0.9


def test_refresh_focus_items_price_anchor_boundaries_are_left_open_right_closed(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'monitor.sqlite3'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        stock = Stock(user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
        session.add(stock)
        session.commit()
        session.refresh(stock)
        item = WatchlistItem(user_id=1, stock_id=stock.id, attention_level=AttentionLevel.MEDIUM, price_anchor=10)

        at_anchor = MonitorService(session)._refresh_focus_items(
            user_id=1,
            run_id=1,
            stocks=[stock],
            candidates=[_candidate_for_stock(stock, score=50)],
            settings={"focus_score_threshold": 55, "focus_score_multipliers": {"medium": 1.0}},
            holdings=[],
            watch_items=[item],
            features_by_stock={
                stock.id: StockMonitorFeatures(stock=stock, quote=AlertQuote(price=10), history=[], current_price=10)
            },
        )[0]
        above_anchor = MonitorService(session)._refresh_focus_items(
            user_id=1,
            run_id=1,
            stocks=[stock],
            candidates=[_candidate_for_stock(stock, score=50)],
            settings={"focus_score_threshold": 55, "focus_score_multipliers": {"medium": 1.0}},
            holdings=[],
            watch_items=[item],
            features_by_stock={
                stock.id: StockMonitorFeatures(stock=stock, quote=AlertQuote(price=10.01), history=[], current_price=10.01)
            },
        )[0]

    assert at_anchor.raw_context["price_anchor_multiplier"]["key"] == "anchor_range_1"
    assert at_anchor.raw_context["price_anchor_multiplier"]["multiplier"] == 1.0
    assert above_anchor.raw_context["price_anchor_multiplier"]["key"] == "anchor_range_2"
    assert above_anchor.raw_context["price_anchor_multiplier"]["multiplier"] == 0.9


def test_refresh_focus_items_uses_configured_default_price_anchor_multiplier(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'monitor.sqlite3'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        stock = Stock(user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
        session.add(stock)
        session.commit()
        session.refresh(stock)
        item = WatchlistItem(user_id=1, stock_id=stock.id, attention_level=AttentionLevel.MEDIUM)

        items = MonitorService(session)._refresh_focus_items(
            user_id=1,
            run_id=1,
            stocks=[stock],
            candidates=[_candidate_for_stock(stock, score=50)],
            settings={
                "focus_score_threshold": 55,
                "focus_score_multipliers": {"medium": 1.0},
                "price_anchor_default_multiplier": 0.6,
            },
            holdings=[],
            watch_items=[item],
            features_by_stock={
                stock.id: StockMonitorFeatures(stock=stock, quote=AlertQuote(price=10), history=[], current_price=10)
            },
        )

    assert items[0].score == 34.8
    assert items[0].raw_context["price_anchor_multiplier"]["key"] == "default"
    assert items[0].raw_context["price_anchor_multiplier"]["multiplier"] == 0.6


def test_focus_alert_events_only_returns_focus_stock_events():
    events = [
        AlertEvent(stock_id=1, title="重点股票", message="重点股票提醒"),
        AlertEvent(stock_id=2, title="普通股票", message="普通股票提醒"),
        AlertEvent(stock_id=None, title="无股票", message="无股票提醒"),
    ]
    focus_items = [
        MonitorFocus(user_id=1, stock_id=1, raw_context={"is_focus": True}),
        MonitorFocus(user_id=1, stock_id=2, raw_context={"is_focus": False}),
    ]

    filtered = _focus_alert_events(events, focus_items)

    assert filtered == [events[0]]


def test_scan_user_creates_events_only_for_new_or_higher_rule_scores(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'monitor.sqlite3'}")
    SQLModel.metadata.create_all(engine)
    price = {"value": 10.8}

    def fake_fetch_quotes(ts_codes: list[str]):
        return {
            "source": "test",
            "quotes": {ts_code: AlertQuote(price=price["value"], source="test") for ts_code in ts_codes},
            "errors": [],
        }

    def fake_fetch_histories(stocks: list[Stock], lookback_days: int):
        return {stock.id: [] for stock in stocks if stock.id is not None}, "test", []

    monkeypatch.setattr("app.monitor.service._fetch_quotes", fake_fetch_quotes)
    monkeypatch.setattr("app.monitor.service._fetch_histories", fake_fetch_histories)

    with Session(engine) as session:
        stock = Stock(user_id=1, ts_code="000001.SZ", symbol="000001", name="平安银行", market=Market.SZSE)
        session.add(stock)
        session.commit()
        session.refresh(stock)
        session.add(Holding(user_id=1, stock_id=stock.id, quantity=100, average_cost=12))
        session.add(MonitorSetting(user_id=1, enabled=True, settings={"cooldown_minutes": 0}))
        session.commit()

        first = asyncio.run(MonitorService(session).scan_user(1, send_notifications=False))
        second = asyncio.run(MonitorService(session).scan_user(1, send_notifications=False))
        price["value"] = 10.0
        third = asyncio.run(MonitorService(session).scan_user(1, send_notifications=False))

        snapshots = session.exec(
            select(MonitorScanSnapshot).order_by(MonitorScanSnapshot.scan_time.asc(), MonitorScanSnapshot.id.asc())
        ).all()

    assert len(first.created_events) == 1
    assert len(second.created_events) == 0
    assert len(third.created_events) == 1
    assert len(snapshots) == 3
    assert snapshots[1].raw_context["skipped_unchanged"] == 1
    assert snapshots[1].summary_text.startswith("# 监控扫描记录")
    assert snapshots[2].score_index["events"]["1:holding_cost_deviation:drop:8"]["score"] > snapshots[1].score_index[
        "events"
    ]["1:holding_cost_deviation:drop:8"]["score"]


def _history(closes: list[float]) -> list[KlinePoint]:
    return _history_from(date(2026, 1, 1), closes)


def _history_from(start: date, closes: list[float]) -> list[KlinePoint]:
    return [
        KlinePoint(
            trade_date=start + timedelta(days=index),
            high=close + 0.1,
            low=close - 0.1,
            close=close,
        )
        for index, close in enumerate(closes)
    ]


def _candidate_for_stock(stock: Stock, score: float) -> MonitorCandidate:
    return MonitorCandidate(
        stock=stock,
        monitor_type=MONITOR_CONSECUTIVE_MOVE,
        fingerprint=f"{stock.id}:test",
        severity=AlertSeverity.WATCH,
        title="测试触发",
        message="测试触发",
        score=score,
        context={"score_breakdown": {"total": score}},
    )
