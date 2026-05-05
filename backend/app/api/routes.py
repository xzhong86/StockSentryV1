from fastapi import APIRouter

from app.api.crud import build_crud_router
from app.models import (
    AiAnalysisProfile,
    AlertEvent,
    AlertRule,
    BrokerStrategy,
    Holding,
    Report,
    Stock,
    SystemSetting,
    TradeRecord,
    WatchlistGroup,
    WatchlistItem,
)

api_router = APIRouter()

api_router.include_router(build_crud_router(Stock, "/stocks", ["stocks"]))
api_router.include_router(build_crud_router(WatchlistGroup, "/watchlist-groups", ["watchlist"]))
api_router.include_router(build_crud_router(WatchlistItem, "/watchlist-items", ["watchlist"]))
api_router.include_router(build_crud_router(Holding, "/holdings", ["portfolio"]))
api_router.include_router(build_crud_router(TradeRecord, "/trades", ["portfolio"]))
api_router.include_router(build_crud_router(BrokerStrategy, "/strategies", ["strategies"]))
api_router.include_router(build_crud_router(AlertRule, "/alert-rules", ["alerts"]))
api_router.include_router(build_crud_router(AlertEvent, "/alert-events", ["alerts"]))
api_router.include_router(build_crud_router(Report, "/reports", ["reports"]))
api_router.include_router(build_crud_router(AiAnalysisProfile, "/ai-profiles", ["ai"]))
api_router.include_router(build_crud_router(SystemSetting, "/settings", ["settings"]))
