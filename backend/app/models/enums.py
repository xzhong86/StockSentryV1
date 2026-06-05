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
    STOCK_PRELIMINARY = "stock_preliminary"


class ReportStatus(StrEnum):
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


class AiStyle(StrEnum):
    CONSERVATIVE = "conservative"
    BALANCED = "balanced"
    AGGRESSIVE = "aggressive"
