from datetime import date, timedelta
from time import perf_counter
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.api.deps import get_current_user
from app.core.database import get_session
from app.models import Stock, User
from app.notifications.bark import BarkNotifier
from app.providers.manager import provider_manager

router = APIRouter(prefix="/debug", tags=["debug"])


@router.get("/data-fetch")
def debug_data_fetch(
    stock_id: int | None = None,
    days: int = 30,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    days = min(max(days, 7), 370)
    stock = _resolve_stock(session, current_user.id, stock_id)
    today = date.today()
    start_date = today - timedelta(days=days)

    stock_basic = _run_test(
        key="stock_basic",
        label="股票基础列表",
        cache_expected=False,
        attempts=[
            lambda: provider_manager.call("get_stock_basic"),
        ],
    )
    daily_quotes = _run_test(
        key="daily_quotes",
        label="日线行情",
        cache_expected=True,
        attempts=[
            lambda: provider_manager.call(
                "get_daily_quotes",
                stock.ts_code,
                start_date=start_date,
                end_date=today,
            ),
            lambda: provider_manager.call(
                "get_daily_quotes",
                stock.ts_code,
                start_date=start_date,
                end_date=today,
            ),
        ],
    )
    daily_basic = _run_test(
        key="daily_basic",
        label="每日基础指标",
        cache_expected=True,
        attempts=[
            lambda: provider_manager.call("get_stock_daily_basic", [stock.ts_code]),
            lambda: provider_manager.call("get_stock_daily_basic", [stock.ts_code]),
        ],
    )
    realtime_quotes = _run_test(
        key="realtime_quotes",
        label="实时行情",
        cache_expected=False,
        attempts=[
            lambda: provider_manager.call("get_realtime_quotes", [stock.ts_code]),
        ],
    )

    return {
        "stock": {
            "id": stock.id,
            "ts_code": stock.ts_code,
            "symbol": stock.symbol,
            "name": stock.name,
        },
        "range": {
            "start_date": start_date,
            "end_date": today,
            "days": days,
        },
        "tests": [stock_basic, daily_quotes, daily_basic, realtime_quotes],
    }


@router.post("/bark-notification")
async def debug_bark_notification(
    _current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    title = "StockSentry Bark 测试"
    message = "这是一条来自调试页面的 Bark 测试通知。"
    try:
        sent = await BarkNotifier().send(title, message)
    except Exception as exc:  # noqa: BLE001 - debug endpoint should return notification failure details
        return {
            "ok": False,
            "sent": False,
            "title": title,
            "message": message,
            "error": str(exc),
        }
    return {
        "ok": sent,
        "sent": sent,
        "title": title,
        "message": message,
        "error": None if sent else "Bark 通知未发送，请检查开关和 BARK_DEVICE_KEY 配置。",
    }


def _resolve_stock(session: Session, user_id: int, stock_id: int | None) -> Stock:
    if stock_id is not None:
        stock = session.get(Stock, stock_id)
        if not stock or stock.user_id != user_id:
            raise HTTPException(status_code=404, detail="Stock not found")
        return stock

    stock = session.exec(
        select(Stock).where(Stock.user_id == user_id).order_by(Stock.id.desc())
    ).first()
    if not stock:
        raise HTTPException(status_code=404, detail="No stock is available for debug tests")
    return stock


def _run_test(
    key: str,
    label: str,
    cache_expected: bool,
    attempts: list[Callable[[], dict[str, Any]]],
) -> dict[str, Any]:
    results = [_run_attempt(index + 1, attempt) for index, attempt in enumerate(attempts)]
    successful = all(result["ok"] for result in results)
    cache_status = _evaluate_cache_status(results, cache_expected)
    cache_ok = cache_status in {"hit", "not_applicable"}

    return {
        "key": key,
        "label": label,
        "ok": successful and cache_ok,
        "cache_expected": cache_expected,
        "cache_status": cache_status,
        "attempts": results,
    }


def _run_attempt(index: int, operation: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    started_at = perf_counter()
    try:
        result = operation()
        elapsed_ms = (perf_counter() - started_at) * 1000
        data = result.get("data", [])
        return {
            "attempt": index,
            "ok": True,
            "latency_ms": round(elapsed_ms, 2),
            "source": result.get("source") or "unavailable",
            "from_cache": result.get("source") == "cache",
            "record_count": len(data) if isinstance(data, list) else None,
            "errors": result.get("errors", []),
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001 - this endpoint reports provider failures
        elapsed_ms = (perf_counter() - started_at) * 1000
        return {
            "attempt": index,
            "ok": False,
            "latency_ms": round(elapsed_ms, 2),
            "source": "unavailable",
            "from_cache": False,
            "record_count": None,
            "errors": [],
            "error": str(exc),
        }


def _evaluate_cache_status(results: list[dict[str, Any]], cache_expected: bool) -> str:
    if not cache_expected:
        return "not_applicable"
    if not results or not all(result["ok"] for result in results):
        return "failed"
    if any(result["from_cache"] for result in results):
        return "hit"
    return "miss"
