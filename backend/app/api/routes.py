from fastapi import APIRouter

from app.api.alerts import router as alerts_router
from app.api.config import router as config_router
from app.api.crud import build_crud_router
from app.api.debug import router as debug_router
from app.api.imports import router as imports_router
from app.api.reports import router as reports_router
from app.api.stocks import router as stocks_router
from app.api.users import router as users_router
from app.models import (
    AiAnalysisProfile,
    AlertEvent,
    Holding,
    MonitorFocus,
    MonitorRun,
    MonitorSetting,
    SystemSetting,
    TradeRecord,
    WatchlistGroup,
    WatchlistItem,
)

api_router = APIRouter()

api_router.include_router(config_router)
api_router.include_router(users_router)
api_router.include_router(stocks_router)
api_router.include_router(alerts_router)
api_router.include_router(imports_router)
api_router.include_router(debug_router)
api_router.include_router(reports_router)
api_router.include_router(build_crud_router(WatchlistGroup, "/watchlist-groups", ["watchlist"]))
api_router.include_router(build_crud_router(WatchlistItem, "/watchlist-items", ["watchlist"]))
api_router.include_router(build_crud_router(Holding, "/holdings", ["portfolio"]))
api_router.include_router(build_crud_router(TradeRecord, "/trades", ["portfolio"]))
api_router.include_router(build_crud_router(AlertEvent, "/alert-events", ["alerts"]))
api_router.include_router(build_crud_router(MonitorRun, "/monitor-runs", ["monitor"]))
api_router.include_router(build_crud_router(MonitorFocus, "/monitor-focus", ["monitor"]))
api_router.include_router(build_crud_router(MonitorSetting, "/monitor-settings", ["monitor"]))
api_router.include_router(build_crud_router(AiAnalysisProfile, "/ai-profiles", ["ai"]))
api_router.include_router(build_crud_router(SystemSetting, "/settings", ["settings"]))
