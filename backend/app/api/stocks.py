from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.api.deps import get_current_user
from app.core.database import get_session
from app.models import Stock, User
from app.models.base import utc_now
from app.models.enums import Market
from app.providers.manager import provider_manager
from app.schemas.stocks import (
    KlinePoint,
    StockBasicInfoRefreshResponse,
    StockCandidate,
    StockCreate,
    StockHistoryResponse,
    StockLookupRequest,
    StockRead,
)

router = APIRouter(prefix="/stocks", tags=["stocks"])


@router.post("", response_model=StockRead)
def create_stock(
    payload: StockCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    existing = session.exec(
        select(Stock).where(
            (Stock.ts_code == payload.ts_code)
            & (Stock.user_id == current_user.id)
        )
    ).first()
    if existing:
        return existing

    stock = Stock(**payload.model_dump(), user_id=current_user.id)
    session.add(stock)
    session.commit()
    session.refresh(stock)
    return stock


@router.get("", response_model=list[StockRead])
def list_stocks(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    return session.exec(
        select(Stock)
        .where(Stock.user_id == current_user.id)
        .order_by(Stock.id.desc())
    ).all()


@router.post("/lookup", response_model=StockCandidate)
def lookup_stock(
    payload: StockLookupRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = payload.query.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Stock name or code is required")

    existing = _find_existing_stock(session, query, current_user.id)
    if existing:
        return _stock_to_candidate(existing, exists=True)

    provider_result = provider_manager.call("get_stock_basic")
    matched = _match_stock_record(query, provider_result["data"])
    if not matched:
        raise HTTPException(status_code=404, detail="Stock not found")

    stock_data = _normalize_stock_record(matched)
    existing_by_ts_code = session.exec(
        select(Stock).where(
            (Stock.ts_code == stock_data["ts_code"])
            & (Stock.user_id == current_user.id)
        )
    ).first()
    if existing_by_ts_code:
        return _stock_to_candidate(existing_by_ts_code, exists=True)

    return StockCandidate(**stock_data, exists=False)


@router.post("/basic-info/refresh", response_model=StockBasicInfoRefreshResponse)
def refresh_stock_basic_info(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stocks = session.exec(
        select(Stock).where(Stock.user_id == current_user.id).order_by(Stock.id.desc())
    ).all()
    provider_result = provider_manager.call("get_stock_basic")
    basic_index = _build_stock_basic_index(provider_result["data"])

    updated = 0
    unchanged = 0
    missing = 0
    now = utc_now()

    for stock in stocks:
        basic = basic_index.get(stock.ts_code) or basic_index.get(stock.symbol)
        if not basic:
            missing += 1
            continue

        changed = _apply_stock_basic_info(stock, basic)
        if changed:
            stock.updated_at = now
            session.add(stock)
            updated += 1
        else:
            unchanged += 1

    if updated:
        session.commit()

    return StockBasicInfoRefreshResponse(
        source=provider_result["source"],
        total=len(stocks),
        updated=updated,
        unchanged=unchanged,
        missing=missing,
        errors=provider_result["errors"],
    )


@router.get("/{stock_id}", response_model=StockRead)
def get_stock(
    stock_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stock = _get_user_stock(session, stock_id, current_user.id)
    return stock


@router.get("/{stock_id}/history", response_model=StockHistoryResponse)
def get_stock_history(
    stock_id: int,
    period: str = "daily",
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stock = _get_user_stock(session, stock_id, current_user.id)
    today = date.today()

    if period == "daily":
        start_date = today - timedelta(days=183)
        provider_result = provider_manager.call(
            "get_daily_quotes",
            stock.ts_code,
            start_date=start_date,
            end_date=today,
        )
    elif period == "weekly":
        start_date = today - timedelta(days=730)
        provider_result = provider_manager.call(
            "get_weekly_quotes",
            stock.ts_code,
            start_date=start_date,
            end_date=today,
        )
    elif period == "monthly":
        start_date = today - timedelta(days=3650)
        provider_result = provider_manager.call(
            "get_monthly_quotes",
            stock.ts_code,
            start_date=start_date,
            end_date=today,
        )
    else:
        raise HTTPException(status_code=422, detail="period must be daily, weekly or monthly")

    points = _normalize_kline_records(provider_result["data"])
    return StockHistoryResponse(
        stock=stock,
        period=period,
        source=provider_result["source"],
        points=points,
    )


@router.delete("/{stock_id}")
def delete_stock(
    stock_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stock = session.get(Stock, stock_id)
    if not stock or stock.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Stock not found")
    session.delete(stock)
    session.commit()
    return {"message": "Deleted"}


def _stock_to_candidate(stock: Stock, exists: bool) -> StockCandidate:
    return StockCandidate(
        id=stock.id,
        ts_code=stock.ts_code,
        symbol=stock.symbol,
        name=stock.name,
        market=stock.market,
        industry=stock.industry,
        area=stock.area,
        list_date=stock.list_date,
        is_active=stock.is_active,
        exists=exists,
    )


def _get_user_stock(session: Session, stock_id: int, user_id: int) -> Stock:
    stock = session.get(Stock, stock_id)
    if not stock or stock.user_id != user_id:
        raise HTTPException(status_code=404, detail="Stock not found")
    return stock


def _normalize_kline_records(records: list[dict[str, Any]]) -> list[KlinePoint]:
    points: list[KlinePoint] = []
    for record in records:
        trade_date = _parse_date(
            record.get("trade_date")
            or record.get("日期")
            or record.get("date")
        )
        open_price = _to_float(record.get("open") or record.get("开盘"))
        high = _to_float(record.get("high") or record.get("最高"))
        low = _to_float(record.get("low") or record.get("最低"))
        close = _to_float(record.get("close") or record.get("收盘"))

        if trade_date is None or None in {open_price, high, low, close}:
            continue

        points.append(
            KlinePoint(
                trade_date=trade_date,
                open=open_price,
                high=high,
                low=low,
                close=close,
                volume=_to_float(record.get("vol") or record.get("volume") or record.get("成交量")),
                amount=_to_float(record.get("amount") or record.get("成交额")),
                pct_chg=_to_float(record.get("pct_chg") or record.get("涨跌幅")),
            )
        )

    return sorted(points, key=lambda point: point.trade_date)


def _find_existing_stock(session: Session, query: str, user_id: int) -> Stock | None:
    normalized = _normalize_query(query)
    stock = session.exec(
        select(Stock).where(
            (
                (Stock.ts_code == query.upper())
                | (Stock.symbol == normalized)
                | (Stock.name == query)
            )
            & (Stock.user_id == user_id)
        )
    ).first()
    return stock


def _match_stock_record(query: str, records: list[dict[str, Any]]) -> dict[str, Any] | None:
    normalized = _normalize_query(query)
    exact_name_match: dict[str, Any] | None = None
    partial_name_match: dict[str, Any] | None = None

    for record in records:
        symbol = _record_symbol(record)
        ts_code = _record_ts_code(record)
        name = _record_name(record)

        if normalized and normalized in {symbol, _normalize_query(ts_code)}:
            return record
        if name == query:
            exact_name_match = record
        elif query in name and partial_name_match is None:
            partial_name_match = record

    return exact_name_match or partial_name_match


def _normalize_stock_record(record: dict[str, Any]) -> dict[str, Any]:
    symbol = _record_symbol(record)
    name = _record_name(record)
    ts_code = _record_ts_code(record) or _build_ts_code(symbol)
    market = _market_from_ts_code(ts_code) or _market_from_symbol(symbol)

    if not symbol or not name or not ts_code or not market:
        raise HTTPException(status_code=422, detail="Resolved stock record is incomplete")

    return {
        "ts_code": ts_code,
        "symbol": symbol,
        "name": name,
        "market": market,
        "industry": _clean_optional(record.get("industry") or record.get("行业")),
        "area": _clean_optional(record.get("area") or record.get("地区")),
        "list_date": _parse_date(record.get("list_date") or record.get("上市时间")),
        "is_active": True,
    }


def _build_stock_basic_index(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for record in records:
        try:
            basic = _normalize_stock_record(record)
        except HTTPException:
            continue
        index[basic["ts_code"]] = basic
        index[basic["symbol"]] = basic
    return index


def _apply_stock_basic_info(stock: Stock, basic: dict[str, Any]) -> bool:
    changed = False

    for field in ("name", "symbol", "industry", "area", "list_date"):
        value = basic.get(field)
        if value is not None and getattr(stock, field) != value:
            setattr(stock, field, value)
            changed = True

    market = basic.get("market")
    if market is not None and stock.market != market:
        stock.market = market
        changed = True

    return changed


def _record_symbol(record: dict[str, Any]) -> str:
    value = record.get("symbol") or record.get("code") or record.get("代码")
    return str(value).strip().zfill(6) if value is not None else ""


def _record_ts_code(record: dict[str, Any]) -> str:
    value = record.get("ts_code")
    return str(value).strip().upper() if value else ""


def _record_name(record: dict[str, Any]) -> str:
    value = record.get("name") or record.get("名称")
    return str(value).strip() if value is not None else ""


def _normalize_query(query: str) -> str:
    normalized = query.strip().upper()
    if "." in normalized:
        normalized = normalized.split(".", 1)[0]
    return normalized.zfill(6) if normalized.isdigit() else normalized


def _build_ts_code(symbol: str) -> str:
    market = _market_from_symbol(symbol)
    suffix = {Market.SSE: "SH", Market.SZSE: "SZ", Market.BSE: "BJ"}.get(market)
    return f"{symbol}.{suffix}" if suffix else ""


def _market_from_ts_code(ts_code: str) -> Market | None:
    suffix = ts_code.rsplit(".", 1)[-1].upper() if "." in ts_code else ""
    return {"SH": Market.SSE, "SZ": Market.SZSE, "BJ": Market.BSE}.get(suffix)


def _market_from_symbol(symbol: str) -> Market | None:
    if symbol.startswith(("600", "601", "603", "605", "688", "689", "900")):
        return Market.SSE
    if symbol.startswith(("000", "001", "002", "003", "300", "301", "200")):
        return Market.SZSE
    if symbol.startswith(("430", "8", "920")):
        return Market.BSE
    return None


def _clean_optional(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _parse_date(value: Any):
    if not value:
        return None
    text = str(value).strip()
    for pattern in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
