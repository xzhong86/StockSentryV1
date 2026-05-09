from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.api.deps import get_current_user
from app.core.database import get_session
from app.models import Stock, User
from app.models.enums import Market
from app.providers.manager import provider_manager
from app.schemas.stocks import StockCandidate, StockCreate, StockLookupRequest, StockRead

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
