from enum import StrEnum


class Market(StrEnum):
    SSE = "SSE"
    SZSE = "SZSE"
    BSE = "BSE"


class AttentionLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class TradeType(StrEnum):
    BUY = "buy"
    SELL = "sell"


class StrategyType(StrEnum):
    BUY_CONDITION = "buy_condition"
    SELL_CONDITION = "sell_condition"
    STOP_LOSS = "stop_loss"
    TAKE_PROFIT = "take_profit"
    GRID = "grid"
    MANUAL = "manual"


class StrategyStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    EXPIRED = "expired"


class AlertSeverity(StrEnum):
    INFO = "info"
    WATCH = "watch"
    WARNING = "warning"
    CRITICAL = "critical"


class ReportType(StrEnum):
    PRE_MARKET = "pre_market"
    MIDDAY = "midday"
    POST_MARKET = "post_market"
    EVENT = "event"


class ReportStatus(StrEnum):
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


class AiStyle(StrEnum):
    CONSERVATIVE = "conservative"
    BALANCED = "balanced"
    AGGRESSIVE = "aggressive"
