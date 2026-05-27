from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.models import Holding, Stock, WatchlistItem
from app.models.enums import AlertSeverity


# 内置监控规则入口：
# - DEFAULT_MONITOR_SETTINGS: 可调参数、规则开关、规则作用范围
# - _evaluate_*: 每条规则的触发条件、提示文案、分数计算
# - _focus_score/_focus_severity: 多条规则命中后的关注分与严重级别聚合

MONITOR_HOLDING_COST_DEVIATION = "holding_cost_deviation"
MONITOR_CONSECUTIVE_MOVE = "consecutive_move"
MONITOR_NEW_EXTREME = "new_extreme"
MONITOR_MULTI_MONTH_NEW_LOW = "multi_month_new_low"
MONITOR_NEAR_52_WEEK_EXTREME = "near_52_week_extreme"

TARGET_GROUP_HOLDING = "holding"
TARGET_GROUP_ALL_WATCHLIST = "all_watchlist"
TARGET_GROUP_HIGH_ATTENTION = "high_attention"
TARGET_GROUP_MEDIUM_HIGH_ATTENTION = "medium_high_attention"

DEFAULT_MONITOR_SETTINGS: dict[str, Any] = {
    "cooldown_minutes": 240,
    "focus_score_threshold": 65,
    "holding_cost_drop_pct": 8,
    "holding_cost_rise_pct": 12,
    "consecutive_days": 3,
    "holding_extreme_windows": [5, 10, 20],
    "multi_month_new_low_windows": [2, 4, 6],
    "near_52_week_extreme_thresholds": [3, 5, 7],
    "history_lookback_days": 370,
    "ai_summary_enabled": False,
    "price_anchor_offsets": [-0.1, 0.01, 0.05, 0.1, 0.2, 0.5],
    "price_anchor_multipliers": [1.2, 1.0, 0.9, 0.8, 0.7, 0.5, 0.3],
    "price_anchor_default_multiplier": 0.7,
    "focus_score_multipliers": {
        TARGET_GROUP_HOLDING: 1.0,
        "high": 0.9,
        "medium": 0.7,
        "low": 0.5,
    },
    "enabled_rules": {
        MONITOR_HOLDING_COST_DEVIATION: True,
        MONITOR_CONSECUTIVE_MOVE: True,
        MONITOR_NEW_EXTREME: True,
        MONITOR_MULTI_MONTH_NEW_LOW: True,
        MONITOR_NEAR_52_WEEK_EXTREME: True,
    },
    "rule_target_groups": {
        MONITOR_CONSECUTIVE_MOVE: [TARGET_GROUP_HOLDING],
        MONITOR_NEW_EXTREME: [TARGET_GROUP_HOLDING],
        MONITOR_MULTI_MONTH_NEW_LOW: [TARGET_GROUP_ALL_WATCHLIST],
        MONITOR_NEAR_52_WEEK_EXTREME: [TARGET_GROUP_ALL_WATCHLIST],
    },
}

MONITOR_SCORE_POLICY: dict[str, Any] = {
    "event_score_cap": 100,
    "event_scores": {
        MONITOR_HOLDING_COST_DEVIATION: {
            "drop": {"base": 25, "deviation_multiplier": 3, "deviation_cap": 45},
            "rise": {"base": 15, "deviation_multiplier": 2, "deviation_cap": 35},
        },
        MONITOR_CONSECUTIVE_MOVE: {
            "down": {"base": 25, "day_multiplier": 8, "day_cap": 45},
            "up": {"base": 15, "day_multiplier": 7, "day_cap": 40},
        },
        MONITOR_NEW_EXTREME: {
            "base": 28,
            "window_divisor": 2,
            "window_cap": 45,
            "low_bonus": 8,
        },
        MONITOR_MULTI_MONTH_NEW_LOW: {
            "base": 15,
            "month_multiplier": 8,
            "month_cap": 45,
            "attention_bonus": {"high": 12, "medium": 5, "low": 0},
        },
        MONITOR_NEAR_52_WEEK_EXTREME: {
            "high": {"base": 24, "tier_anchor": 7, "tier_multiplier": 7, "warning_bonus": 8},
            "low": {"base": 32, "tier_anchor": 7, "tier_multiplier": 8, "critical_bonus": 12, "warning_bonus": 6},
        },
    },
    "focus_score": {
        "event_count_bonus_per_event": 8,
        "event_count_bonus_cap": 30,
        "critical_bonus": 12,
        "warning_bonus": 6,
        "score_cap": 100,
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
    new_low_month_windows: list[int] = field(default_factory=list)
    fifty_two_week_high: float | None = None
    fifty_two_week_low: float | None = None
    source: str = "unavailable"
    errors: list[dict[str, str]] = field(default_factory=list)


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


def _evaluate_holding(
    stock: Stock,
    holding: Holding,
    features: StockMonitorFeatures,
    settings: dict[str, Any],
) -> list[MonitorCandidate]:
    candidates: list[MonitorCandidate] = []
    if not _rule_enabled(settings, MONITOR_HOLDING_COST_DEVIATION):
        return candidates

    current_price = features.current_price
    if current_price is not None and holding.average_cost > 0:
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
                    _score_holding_cost_deviation("drop", deviation_pct),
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
                    _score_holding_cost_deviation("rise", deviation_pct),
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
                _score_consecutive_move("down", features.consecutive_down_days),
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
                _score_consecutive_move("up", features.consecutive_up_days),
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


def _evaluate_multi_month_new_low(
    stock: Stock,
    item: WatchlistItem | None,
    features: StockMonitorFeatures,
    settings: dict[str, Any],
    is_holding: bool,
) -> list[MonitorCandidate]:
    candidates: list[MonitorCandidate] = []
    if not _rule_enabled(settings, MONITOR_MULTI_MONTH_NEW_LOW):
        return candidates
    attention_level = item.attention_level.value if item is not None else None
    scope = "holding" if is_holding else "watchlist"
    scope_label = "持仓" if is_holding else "关注池"
    for window in _dominant_extreme_windows(
        features.new_low_month_windows,
        _multi_month_new_low_months(settings.get("multi_month_new_low_windows")),
    ):
        severity = AlertSeverity.WARNING if window >= 4 else AlertSeverity.WATCH
        candidates.append(
            _candidate(
                stock,
                MONITOR_MULTI_MONTH_NEW_LOW,
                f"{window}m",
                severity,
                f"{stock.name} 创近 {window} 个月新低",
                f"{scope_label}股票出现近 {window} 个月新低，需要复核关注逻辑",
                _score_multi_month_new_low(window, attention_level),
                {
                    "scope": scope,
                    "window_months": window,
                    "attention_level": attention_level,
                    "is_holding": is_holding,
                },
            )
        )
    return candidates


def _evaluate_near_52_week_extreme(
    stock: Stock,
    item: WatchlistItem | None,
    features: StockMonitorFeatures,
    settings: dict[str, Any],
    is_holding: bool,
) -> list[MonitorCandidate]:
    candidates: list[MonitorCandidate] = []
    if not _rule_enabled(settings, MONITOR_NEAR_52_WEEK_EXTREME):
        return candidates
    current_price = features.current_price
    thresholds = _near_52_week_thresholds(settings.get("near_52_week_extreme_thresholds"))
    if current_price is None or current_price <= 0 or not thresholds:
        return candidates

    scope = _scope_name(item, is_holding)
    scope_label = "持仓" if scope == "holding" else "关注池"
    high = features.fifty_two_week_high
    low = features.fifty_two_week_low

    high_tier = _matched_near_high_tier(current_price, high, thresholds)
    if high_tier is not None and high is not None:
        distance_pct = (high - current_price) / high * 100
        severity = AlertSeverity.WARNING if high_tier <= 3 else AlertSeverity.WATCH
        candidates.append(
            _candidate(
                stock,
                MONITOR_NEAR_52_WEEK_EXTREME,
                f"{scope}:high:{high_tier:g}pct",
                severity,
                f"{stock.name} 接近 52 周高位",
                f"{scope_label}股票当前价 {current_price:.2f} 距 52 周高位 {high:.2f} 约 {max(distance_pct, 0):.2f}%",
                _score_near_52_week_extreme("high", high_tier, severity),
                {
                    "scope": scope,
                    "direction": "high",
                    "current_price": current_price,
                    "fifty_two_week_high": high,
                    "distance_pct": distance_pct,
                    "threshold_pct": high_tier,
                },
            )
        )

    low_tier = _matched_near_low_tier(current_price, low, thresholds)
    if low_tier is not None and low is not None:
        distance_pct = (current_price - low) / low * 100
        severity = AlertSeverity.CRITICAL if low_tier <= 3 else AlertSeverity.WARNING if low_tier <= 5 else AlertSeverity.WATCH
        candidates.append(
            _candidate(
                stock,
                MONITOR_NEAR_52_WEEK_EXTREME,
                f"{scope}:low:{low_tier:g}pct",
                severity,
                f"{stock.name} 接近 52 周低位",
                f"{scope_label}股票当前价 {current_price:.2f} 距 52 周低位 {low:.2f} 约 {max(distance_pct, 0):.2f}%",
                _score_near_52_week_extreme("low", low_tier, severity),
                {
                    "scope": scope,
                    "direction": "low",
                    "current_price": current_price,
                    "fifty_two_week_low": low,
                    "distance_pct": distance_pct,
                    "threshold_pct": low_tier,
                },
            )
        )
    return candidates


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
        new_low_month_windows=_new_low_month_windows(history),
        fifty_two_week_high=_fifty_two_week_high(history),
        fifty_two_week_low=_fifty_two_week_low(history),
        source=source,
        errors=errors,
    )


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


def _focus_score(
    candidates: list[MonitorCandidate],
    multiplier: float = 1.0,
    price_anchor_multiplier: float = 1.0,
) -> float:
    return _focus_score_breakdown(candidates, multiplier, price_anchor_multiplier)["total"]


def _focus_score_breakdown(
    candidates: list[MonitorCandidate],
    multiplier: float = 1.0,
    price_anchor_multiplier: float = 1.0,
) -> dict[str, Any]:
    policy = MONITOR_SCORE_POLICY["focus_score"]
    max_score = max((candidate.score for candidate in candidates), default=0)
    event_count_bonus = min(
        len(candidates) * float(policy["event_count_bonus_per_event"]),
        float(policy["event_count_bonus_cap"]),
    )
    critical_bonus = float(policy["critical_bonus"]) if any(
        candidate.severity == AlertSeverity.CRITICAL for candidate in candidates
    ) else 0
    warning_bonus = float(policy["warning_bonus"]) if any(
        candidate.severity == AlertSeverity.WARNING for candidate in candidates
    ) else 0
    raw_score = max_score + event_count_bonus + critical_bonus + warning_bonus
    combined_multiplier = multiplier * price_anchor_multiplier
    adjusted_score = raw_score * combined_multiplier
    total = round(min(adjusted_score, float(policy["score_cap"])), 2)
    return {
        "max_event_score": round(max_score, 2),
        "event_count": len(candidates),
        "event_count_bonus": round(event_count_bonus, 2),
        "critical_bonus": round(critical_bonus, 2),
        "warning_bonus": round(warning_bonus, 2),
        "raw_score": round(raw_score, 2),
        "attention_multiplier": round(multiplier, 4),
        "price_anchor_multiplier": round(price_anchor_multiplier, 4),
        "combined_multiplier": round(combined_multiplier, 4),
        "adjusted_score": round(adjusted_score, 2),
        "cap": policy["score_cap"],
        "total": total,
    }


def _focus_severity(score: float, candidates: list[MonitorCandidate]) -> AlertSeverity:
    if score >= 85 or any(candidate.severity == AlertSeverity.CRITICAL for candidate in candidates):
        return AlertSeverity.CRITICAL
    if score >= 65 or any(candidate.severity == AlertSeverity.WARNING for candidate in candidates):
        return AlertSeverity.WARNING
    return AlertSeverity.WATCH


def _rule_enabled(settings: dict[str, Any], monitor_type: str) -> bool:
    enabled_rules = settings.get("enabled_rules")
    if not isinstance(enabled_rules, dict):
        return True
    return bool(enabled_rules.get(monitor_type, True))


def _target_groups(settings: dict[str, Any], monitor_type: str) -> list[str]:
    target_groups = settings.get("rule_target_groups")
    if not isinstance(target_groups, dict):
        return list(DEFAULT_MONITOR_SETTINGS["rule_target_groups"].get(monitor_type, []))
    groups = target_groups.get(monitor_type)
    if not isinstance(groups, list):
        return list(DEFAULT_MONITOR_SETTINGS["rule_target_groups"].get(monitor_type, []))
    return [str(group) for group in groups]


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


def _new_low_month_windows(history: list[KlinePoint]) -> list[int]:
    if not history:
        return []
    matched: list[int] = []
    latest = history[-1]
    for months in (2, 4, 6):
        cutoff = _add_months(latest.trade_date, -months)
        if history[0].trade_date > cutoff:
            continue
        points = [point for point in history if point.trade_date >= cutoff]
        if len(points) < 3:
            continue
        if latest.low <= min(point.low for point in points):
            matched.append(months)
    return matched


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
    score: float | dict[str, Any],
    context: dict[str, Any],
) -> MonitorCandidate:
    score_breakdown = _coerce_score_breakdown(score)
    return MonitorCandidate(
        stock=stock,
        monitor_type=monitor_type,
        fingerprint=f"{stock.id}:{monitor_type}:{condition_key}",
        severity=severity,
        title=title,
        message=message,
        score=score_breakdown["total"],
        context={"monitor_type": monitor_type, **context, "score_breakdown": score_breakdown},
    )


def _extreme_candidate(stock: Stock, scope: str, direction: str, window: int, severity: AlertSeverity) -> MonitorCandidate:
    label = _window_label(window)
    title = f"{stock.name} 创近 {label}新{'高' if direction == 'high' else '低'}"
    message = f"{'持仓' if scope == 'holding' else '关注池'}股票出现近 {label}新{'高' if direction == 'high' else '低'}"
    return _candidate(
        stock,
        MONITOR_NEW_EXTREME,
        f"{scope}:{direction}:{window}d",
        severity,
        title,
        message,
        _score_new_extreme(direction, window),
        {"scope": scope, "direction": direction, "window_days": window, "window_label": label},
    )


def _score_holding_cost_deviation(direction: str, deviation_pct: float) -> dict[str, Any]:
    policy = MONITOR_SCORE_POLICY["event_scores"][MONITOR_HOLDING_COST_DEVIATION][direction]
    deviation_score = min(abs(deviation_pct) * float(policy["deviation_multiplier"]), float(policy["deviation_cap"]))
    return _event_score_breakdown(
        MONITOR_HOLDING_COST_DEVIATION,
        direction,
        float(policy["base"]),
        [
            {
                "key": "deviation_score",
                "label": "成本偏离幅度加分",
                "value": deviation_score,
                "formula": f"min(abs(deviation_pct) * {policy['deviation_multiplier']}, {policy['deviation_cap']})",
            }
        ],
    )


def _score_consecutive_move(direction: str, days: int) -> dict[str, Any]:
    policy = MONITOR_SCORE_POLICY["event_scores"][MONITOR_CONSECUTIVE_MOVE][direction]
    day_score = min(days * float(policy["day_multiplier"]), float(policy["day_cap"]))
    return _event_score_breakdown(
        MONITOR_CONSECUTIVE_MOVE,
        direction,
        float(policy["base"]),
        [
            {
                "key": "day_score",
                "label": "连续交易日加分",
                "value": day_score,
                "formula": f"min(days * {policy['day_multiplier']}, {policy['day_cap']})",
            }
        ],
    )


def _score_new_extreme(direction: str, window: int) -> dict[str, Any]:
    policy = MONITOR_SCORE_POLICY["event_scores"][MONITOR_NEW_EXTREME]
    window_score = min(window / float(policy["window_divisor"]), float(policy["window_cap"]))
    low_bonus = float(policy["low_bonus"]) if direction == "low" else 0
    return _event_score_breakdown(
        MONITOR_NEW_EXTREME,
        direction,
        float(policy["base"]),
        [
            {
                "key": "window_score",
                "label": "窗口跨度加分",
                "value": window_score,
                "formula": f"min(window / {policy['window_divisor']}, {policy['window_cap']})",
            },
            {"key": "low_bonus", "label": "新低风险加分", "value": low_bonus},
        ],
    )


def _score_multi_month_new_low(window: int, attention_level: str | None) -> dict[str, Any]:
    policy = MONITOR_SCORE_POLICY["event_scores"][MONITOR_MULTI_MONTH_NEW_LOW]
    month_score = min(window * float(policy["month_multiplier"]), float(policy["month_cap"]))
    attention_bonus = float(policy["attention_bonus"].get(attention_level or "", 0))
    return _event_score_breakdown(
        MONITOR_MULTI_MONTH_NEW_LOW,
        "low",
        float(policy["base"]),
        [
            {
                "key": "month_score",
                "label": "月份跨度加分",
                "value": month_score,
                "formula": f"min(months * {policy['month_multiplier']}, {policy['month_cap']})",
            },
            {
                "key": "attention_bonus",
                "label": "关注级别加分",
                "value": attention_bonus,
                "attention_level": attention_level,
            },
        ],
    )


def _score_near_52_week_extreme(direction: str, tier: float, severity: AlertSeverity) -> dict[str, Any]:
    policy = MONITOR_SCORE_POLICY["event_scores"][MONITOR_NEAR_52_WEEK_EXTREME][direction]
    tier_score = (float(policy["tier_anchor"]) - tier) * float(policy["tier_multiplier"])
    severity_bonus = 0
    if severity == AlertSeverity.CRITICAL:
        severity_bonus = float(policy.get("critical_bonus", 0))
    elif severity == AlertSeverity.WARNING:
        severity_bonus = float(policy.get("warning_bonus", 0))
    return _event_score_breakdown(
        MONITOR_NEAR_52_WEEK_EXTREME,
        direction,
        float(policy["base"]),
        [
            {
                "key": "tier_score",
                "label": "接近档位加分",
                "value": tier_score,
                "formula": f"({policy['tier_anchor']} - threshold_pct) * {policy['tier_multiplier']}",
            },
            {"key": "severity_bonus", "label": "严重度加分", "value": severity_bonus, "severity": severity.value},
        ],
    )


def _event_score_breakdown(
    monitor_type: str,
    condition: str,
    base: float,
    components: list[dict[str, Any]],
) -> dict[str, Any]:
    subtotal = base + sum(float(component.get("value", 0)) for component in components)
    cap = float(MONITOR_SCORE_POLICY["event_score_cap"])
    return {
        "monitor_type": monitor_type,
        "condition": condition,
        "base": round(base, 2),
        "components": [
            {**component, "value": round(float(component.get("value", 0)), 2)}
            for component in components
            if float(component.get("value", 0)) != 0
        ],
        "raw_score": round(subtotal, 2),
        "cap": cap,
        "total": round(min(subtotal, cap), 2),
    }


def _coerce_score_breakdown(score: float | dict[str, Any]) -> dict[str, Any]:
    if isinstance(score, dict):
        return score
    rounded_score = round(float(score), 2)
    return {
        "base": rounded_score,
        "components": [],
        "raw_score": rounded_score,
        "cap": MONITOR_SCORE_POLICY["event_score_cap"],
        "total": rounded_score,
    }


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


def _multi_month_new_low_months(value: Any) -> list[int]:
    values = _int_list(value)
    if not values:
        return list(DEFAULT_MONITOR_SETTINGS["multi_month_new_low_windows"])
    if values == [21, 63, 126]:
        return list(DEFAULT_MONITOR_SETTINGS["multi_month_new_low_windows"])
    months = []
    for item in values:
        months.append(max(round(item / 21), 1) if item > 12 else item)
    return sorted({month for month in months if month > 0})


def _near_52_week_thresholds(value: Any) -> list[float]:
    if not isinstance(value, list):
        return list(DEFAULT_MONITOR_SETTINGS["near_52_week_extreme_thresholds"])
    thresholds: list[float] = []
    for item in value:
        try:
            threshold = float(item)
        except (TypeError, ValueError):
            continue
        if threshold > 0:
            thresholds.append(threshold)
    return sorted(set(thresholds))


def _history_lookback_days(value: Any) -> int:
    try:
        days = int(value)
    except (TypeError, ValueError):
        days = int(DEFAULT_MONITOR_SETTINGS["history_lookback_days"])
    return max(days, int(DEFAULT_MONITOR_SETTINGS["history_lookback_days"]))


def _matched_near_high_tier(current_price: float, high: float | None, thresholds: list[float]) -> float | None:
    if high is None or high <= 0:
        return None
    matched = [threshold for threshold in thresholds if current_price >= high * (1 - threshold / 100)]
    return min(matched) if matched else None


def _matched_near_low_tier(current_price: float, low: float | None, thresholds: list[float]) -> float | None:
    if low is None or low <= 0:
        return None
    matched = [threshold for threshold in thresholds if current_price <= low * (1 + threshold / 100)]
    return min(matched) if matched else None


def _fifty_two_week_high(history: list[KlinePoint]) -> float | None:
    highs = [point.high for point in history if point.high is not None]
    return max(highs) if highs else None


def _fifty_two_week_low(history: list[KlinePoint]) -> float | None:
    lows = [point.low for point in history if point.low is not None]
    return min(lows) if lows else None


def _add_months(value: date, months: int) -> date:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, monthrange(year, month)[1])
    return date(year, month, day)
