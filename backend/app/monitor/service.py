from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlmodel import Session, delete, select

from app.models import (
    AlertEvent,
    Holding,
    MonitorFocus,
    MonitorRun,
    MonitorScanSnapshot,
    MonitorSetting,
    Stock,
    WatchlistItem,
)
from app.models.base import utc_now
from app.models.enums import AlertSeverity
from app.notifications.bark import BarkNotifier
from app.providers.manager import provider_manager
from app.monitor.rules import (
    DEFAULT_MONITOR_SETTINGS,
    MONITOR_CONSECUTIVE_MOVE,
    MONITOR_MULTI_MONTH_NEW_LOW,
    MONITOR_NEAR_52_WEEK_EXTREME,
    MONITOR_NEW_EXTREME,
    AlertQuote,
    KlinePoint,
    MonitorCandidate,
    StockMonitorFeatures,
    _build_features,
    _evaluate_consecutive_move,
    _evaluate_holding,
    _evaluate_multi_month_new_low,
    _evaluate_near_52_week_extreme,
    _evaluate_new_extreme,
    _focus_score,
    _focus_score_breakdown,
    _focus_severity,
    _history_lookback_days,
    _multi_month_new_low_months,
    _near_52_week_thresholds,
    _target_stock_ids,
)


@dataclass
class AlertScanResult:
    run: MonitorRun
    created_events: list[AlertEvent]
    focus_items: list[MonitorFocus]
    skipped_duplicates: int
    source: str
    errors: list[dict[str, str]]


class MonitorService:
    def __init__(self, session: Session) -> None:
        self.session = session

    async def scan_user(self, user_id: int, send_notifications: bool = True) -> AlertScanResult:
        monitor_setting = _get_or_create_setting(self.session, user_id)
        settings = _merge_settings(monitor_setting)
        previous_snapshot = _latest_scan_snapshot(self.session, user_id)
        run = MonitorRun(user_id=user_id, status="running")
        self.session.add(run)
        self.session.commit()
        self.session.refresh(run)
        if not monitor_setting.enabled:
            run.status = "disabled"
            finished_at = utc_now()
            run.finished_at = finished_at
            run.source = "disabled"
            self.session.add(run)
            self.session.add(
                _build_scan_snapshot(
                    user_id=user_id,
                    run=run,
                    candidates=[],
                    focus_items=[],
                    created_events=[],
                    skipped_duplicates=0,
                    skipped_unchanged=0,
                    checked_stocks=0,
                    checked_holdings=0,
                    checked_watchlist=0,
                    source=run.source,
                    errors=[],
                    scan_time=finished_at,
                )
            )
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
            (MONITOR_MULTI_MONTH_NEW_LOW, _evaluate_multi_month_new_low),
            (MONITOR_NEAR_52_WEEK_EXTREME, _evaluate_near_52_week_extreme),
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
        skipped_unchanged = 0
        cooldown_minutes = int(settings["cooldown_minutes"])
        previous_score_index = previous_snapshot.score_index if previous_snapshot is not None else {}
        for candidate in candidates:
            if not _is_new_scan_situation(candidate, previous_score_index):
                skipped_unchanged += 1
                continue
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

        focus_items = self._refresh_focus_items(
            user_id,
            run.id,
            stocks,
            candidates,
            settings,
            holdings,
            watch_items,
            features_by_stock,
        )
        focus_count = sum(1 for item in focus_items if item.raw_context.get("is_focus") is True)
        if created_events and send_notifications:
            await self._send_bark_notifications(_focus_alert_events(created_events, focus_items))

        finished_at = utc_now()
        run.status = "completed"
        run.finished_at = finished_at
        run.checked_stocks = len(stocks)
        run.checked_holdings = len(holdings)
        run.checked_watchlist = len(watch_items)
        run.created_events = len(created_events)
        run.skipped_duplicates = skipped_duplicates
        run.focus_count = focus_count
        run.source = _join_sources(quote_result["source"], history_source)
        run.errors = [*quote_result["errors"], *history_errors]
        self.session.add(run)
        self.session.add(
            _build_scan_snapshot(
                user_id=user_id,
                run=run,
                candidates=candidates,
                focus_items=focus_items,
                created_events=created_events,
                skipped_duplicates=skipped_duplicates,
                skipped_unchanged=skipped_unchanged,
                checked_stocks=len(stocks),
                checked_holdings=len(holdings),
                checked_watchlist=len(watch_items),
                source=run.source,
                errors=run.errors,
                scan_time=finished_at,
            )
        )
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
        holdings: list[Holding] | None = None,
        watch_items: list[WatchlistItem] | None = None,
        features_by_stock: dict[int, StockMonitorFeatures] | None = None,
    ) -> list[MonitorFocus]:
        threshold = float(settings["focus_score_threshold"])
        holding_stock_ids = {holding.stock_id for holding in holdings or []}
        watch_item_by_stock_id = {item.stock_id: item for item in watch_items or []}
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
            multiplier_context = _focus_multiplier_context(settings, stock_id, holding_stock_ids, watch_item_by_stock_id)
            anchor_context = _price_anchor_multiplier_context(
                settings,
                watch_item_by_stock_id.get(stock_id),
                (features_by_stock or {}).get(stock_id),
            )
            score_breakdown = _focus_score_breakdown(
                stock_candidates,
                multiplier_context["multiplier"],
                anchor_context["multiplier"],
            )
            score = (
                _focus_score(stock_candidates, multiplier_context["multiplier"], anchor_context["multiplier"])
                if stock_candidates
                else 0
            )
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
                    "score_breakdown": score_breakdown,
                    "score_multiplier": multiplier_context,
                    "price_anchor_multiplier": anchor_context,
                    "events": [
                        {
                            "monitor_type": candidate.monitor_type,
                            "fingerprint": candidate.fingerprint,
                            "score": candidate.score,
                            "message": candidate.message,
                            "score_breakdown": candidate.context.get("score_breakdown"),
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


AlertMonitor = MonitorService


def _latest_scan_snapshot(session: Session, user_id: int) -> MonitorScanSnapshot | None:
    return session.exec(
        select(MonitorScanSnapshot)
        .where(MonitorScanSnapshot.user_id == user_id)
        .order_by(MonitorScanSnapshot.scan_time.desc(), MonitorScanSnapshot.id.desc())
        .limit(1)
    ).first()


def _is_new_scan_situation(candidate: MonitorCandidate, previous_score_index: dict[str, Any] | None) -> bool:
    events = previous_score_index.get("events") if isinstance(previous_score_index, dict) else None
    if not isinstance(events, dict):
        return True
    previous = events.get(candidate.fingerprint)
    if not isinstance(previous, dict):
        return True
    previous_score = _to_float(previous.get("score"))
    if previous_score is None:
        return True
    return candidate.score > previous_score


def _build_scan_snapshot(
    *,
    user_id: int,
    run: MonitorRun,
    candidates: list[MonitorCandidate],
    focus_items: list[MonitorFocus],
    created_events: list[AlertEvent],
    skipped_duplicates: int,
    skipped_unchanged: int,
    checked_stocks: int,
    checked_holdings: int,
    checked_watchlist: int,
    source: str,
    errors: list[dict[str, str]],
    scan_time,
) -> MonitorScanSnapshot:
    score_index = _scan_score_index(candidates)
    raw_context = {
        "status": run.status,
        "checked_stocks": checked_stocks,
        "checked_holdings": checked_holdings,
        "checked_watchlist": checked_watchlist,
        "candidate_count": len(candidates),
        "created_event_count": len(created_events),
        "skipped_duplicates": skipped_duplicates,
        "skipped_unchanged": skipped_unchanged,
        "focus_count": sum(1 for item in focus_items if item.raw_context.get("is_focus") is True),
        "source": source,
        "errors": errors,
        "focus_items": [_snapshot_focus_item(item) for item in focus_items],
    }
    return MonitorScanSnapshot(
        user_id=user_id,
        run_id=run.id,
        scan_date=scan_time.date(),
        scan_time=scan_time,
        summary_text=_scan_summary_text(scan_time, raw_context, candidates, focus_items, created_events),
        score_index=score_index,
        raw_context=raw_context,
    )


def _scan_score_index(candidates: list[MonitorCandidate]) -> dict[str, Any]:
    events: dict[str, dict[str, Any]] = {}
    for candidate in candidates:
        events[candidate.fingerprint] = {
            "score": round(candidate.score, 2),
            "monitor_type": candidate.monitor_type,
            "stock_id": candidate.stock.id,
            "stock_name": candidate.stock.name,
            "severity": candidate.severity,
            "title": candidate.title,
        }
    return {"version": 1, "events": events}


def _snapshot_focus_item(item: MonitorFocus) -> dict[str, Any]:
    return {
        "stock_id": item.stock_id,
        "run_id": item.run_id,
        "severity": item.severity,
        "score": round(item.score, 2),
        "event_count": item.event_count,
        "is_focus": item.raw_context.get("is_focus") is True,
        "reasons": item.reasons,
    }


def _scan_summary_text(
    scan_time,
    raw_context: dict[str, Any],
    candidates: list[MonitorCandidate],
    focus_items: list[MonitorFocus],
    created_events: list[AlertEvent],
) -> str:
    lines = [
        f"# 监控扫描记录 {scan_time:%Y-%m-%d %H:%M:%S}",
        "",
        f"- 状态：{raw_context['status']}",
        f"- 数据源：{raw_context['source']}",
        f"- 检查股票：{raw_context['checked_stocks']}，持仓：{raw_context['checked_holdings']}，关注：{raw_context['checked_watchlist']}",
        f"- 触发规则：{raw_context['candidate_count']}，新增提醒：{raw_context['created_event_count']}",
        f"- 非新情况跳过：{raw_context['skipped_unchanged']}，冷却跳过：{raw_context['skipped_duplicates']}",
        f"- 重点关注：{raw_context['focus_count']}",
    ]
    if created_events:
        lines.extend(["", "## 新增提醒"])
        for event in created_events:
            lines.append(f"- {event.title}（评分 {event.score:.2f}）：{event.message}")
    if candidates:
        lines.extend(["", "## 本次规则结果"])
        for candidate in sorted(candidates, key=lambda item: item.score, reverse=True):
            lines.append(
                f"- {candidate.stock.name} {candidate.monitor_type} "
                f"评分 {candidate.score:.2f}：{candidate.message}"
            )
    if focus_items:
        lines.extend(["", "## 关注评分"])
        for item in sorted(focus_items, key=lambda focus: focus.score, reverse=True):
            focus_label = "重点关注" if item.raw_context.get("is_focus") is True else "普通记录"
            lines.append(f"- 股票 {item.stock_id} {focus_label}，聚合评分 {item.score:.2f}，原因：{'；'.join(item.reasons)}")
    if raw_context["errors"]:
        lines.extend(["", "## 数据错误"])
        for error in raw_context["errors"]:
            lines.append(f"- {error.get('source', 'unknown')}: {error.get('error', '')}")
    return "\n".join(lines)


def _focus_alert_events(events: list[AlertEvent], focus_items: list[MonitorFocus]) -> list[AlertEvent]:
    focus_stock_ids = {
        item.stock_id
        for item in focus_items
        if item.raw_context.get("is_focus") is True
    }
    return [
        event
        for event in events
        if event.stock_id is not None and event.stock_id in focus_stock_ids
    ]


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
    settings["focus_score_multipliers"] = {
        **DEFAULT_MONITOR_SETTINGS["focus_score_multipliers"],
        **(settings.get("focus_score_multipliers") if isinstance(settings.get("focus_score_multipliers"), dict) else {}),
    }
    settings["price_anchor_offsets"] = _numeric_list(
        settings.get("price_anchor_offsets"),
        DEFAULT_MONITOR_SETTINGS["price_anchor_offsets"],
        expected_length=6,
    )
    settings["price_anchor_multipliers"] = _numeric_list(
        settings.get("price_anchor_multipliers"),
        DEFAULT_MONITOR_SETTINGS["price_anchor_multipliers"],
        expected_length=7,
    )
    settings["price_anchor_default_multiplier"] = _setting_float(
        settings.get("price_anchor_default_multiplier"),
        DEFAULT_MONITOR_SETTINGS["price_anchor_default_multiplier"],
    )
    settings["multi_month_new_low_windows"] = _multi_month_new_low_months(settings.get("multi_month_new_low_windows"))
    settings["near_52_week_extreme_thresholds"] = _near_52_week_thresholds(
        settings.get("near_52_week_extreme_thresholds")
    )
    settings["history_lookback_days"] = _history_lookback_days(settings.get("history_lookback_days"))
    return settings


def _focus_multiplier_context(
    settings: dict[str, Any],
    stock_id: int,
    holding_stock_ids: set[int],
    watch_item_by_stock_id: dict[int, WatchlistItem],
) -> dict[str, Any]:
    multipliers = settings.get("focus_score_multipliers")
    if not isinstance(multipliers, dict):
        multipliers = DEFAULT_MONITOR_SETTINGS["focus_score_multipliers"]
    if stock_id in holding_stock_ids:
        key = "holding"
        label = "持仓股票"
    else:
        item = watch_item_by_stock_id.get(stock_id)
        key = item.attention_level.value if item is not None else "medium"
        label = {"high": "高关注", "medium": "中关注", "low": "低关注"}.get(key, "中关注")
    try:
        multiplier = float(multipliers.get(key, DEFAULT_MONITOR_SETTINGS["focus_score_multipliers"].get(key, 1)))
    except (TypeError, ValueError):
        multiplier = float(DEFAULT_MONITOR_SETTINGS["focus_score_multipliers"].get(key, 1))
    return {"key": key, "label": label, "multiplier": multiplier}


def _price_anchor_multiplier_context(
    settings: dict[str, Any],
    watch_item: WatchlistItem | None,
    features: StockMonitorFeatures | None,
) -> dict[str, Any]:
    anchor = watch_item.price_anchor if watch_item is not None else None
    current_price = features.current_price if features is not None else None
    default_multiplier = _setting_float(
        settings.get("price_anchor_default_multiplier"),
        DEFAULT_MONITOR_SETTINGS["price_anchor_default_multiplier"],
    )
    if anchor is None or anchor <= 0:
        return {
            "key": "default",
            "label": "未设置锚点",
            "multiplier": default_multiplier,
            "price_anchor": anchor,
            "current_price": current_price,
            "boundary": None,
        }
    if current_price is None or current_price <= 0:
        return {
            "key": "default",
            "label": "当前价不可用",
            "multiplier": default_multiplier,
            "price_anchor": anchor,
            "current_price": current_price,
            "boundary": None,
        }

    offsets = _numeric_list(
        settings.get("price_anchor_offsets"),
        DEFAULT_MONITOR_SETTINGS["price_anchor_offsets"],
        expected_length=6,
    )
    multipliers = _numeric_list(
        settings.get("price_anchor_multipliers"),
        DEFAULT_MONITOR_SETTINGS["price_anchor_multipliers"],
        expected_length=7,
    )
    previous_boundary: float | None = None
    for index, offset in enumerate(offsets):
        boundary = anchor * (1 + offset)
        if current_price <= boundary:
            return {
                "key": f"anchor_range_{index}",
                "label": _price_anchor_range_label(anchor, previous_boundary, boundary),
                "multiplier": multipliers[index],
                "price_anchor": anchor,
                "current_price": current_price,
                "boundary": round(boundary, 4),
            }
        previous_boundary = boundary
    return {
        "key": f"anchor_range_{len(offsets)}",
        "label": _price_anchor_range_label(anchor, previous_boundary, None),
        "multiplier": multipliers[-1],
        "price_anchor": anchor,
        "current_price": current_price,
        "boundary": None,
    }


def _price_anchor_range_label(anchor: float, lower: float | None, upper: float | None) -> str:
    if lower is None and upper is not None:
        return f"当前价 <= 锚点价 {anchor:.2f} 的 {upper / anchor:.0%}"
    if lower is not None and upper is not None:
        return f"{lower:.2f} < 当前价 <= {upper:.2f}"
    if lower is not None:
        return f"当前价 > {lower:.2f}"
    return "锚点默认区间"


def _numeric_list(value: Any, fallback: Any, expected_length: int) -> list[float]:
    if not isinstance(value, list) or len(value) != expected_length:
        value = fallback
    try:
        return [float(item) for item in value]
    except (TypeError, ValueError):
        return [float(item) for item in fallback]


def _setting_float(value: Any, fallback: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(fallback)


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
