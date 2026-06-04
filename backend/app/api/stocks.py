import logging
from datetime import date, datetime, timedelta
from time import perf_counter
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select

from app.api.deps import get_current_user
from app.core.database import get_session
from app.models import Holding, HoldingHistory, Stock, TradeRecord, User, WatchlistItem
from app.models.base import utc_now
from app.models.enums import AttentionLevel, Market, TradeType
from app.providers.manager import provider_manager
from app.schemas.stocks import (
    HoldingRead,
    HoldingHistoryRead,
    FinancialTrendPoint,
    IndustryIndexBasic,
    IndustryIndexTrendResponse,
    KlinePoint,
    StockBasicInfoRefreshResponse,
    StockCandidate,
    StockCreate,
    StockDerivedMetrics,
    StockHistoryResponse,
    StockListItem,
    StockLookupRequest,
    StockPortfolioItem,
    StockPriceDistributionResponse,
    StockProfileRead,
    StockProfileUpdate,
    StockFinancialTrendResponse,
    StockQuote,
    StockRead,
    StockSnapshotResponse,
    StockValuationPoint,
    StockValuationResponse,
    TradeRecordCreate,
    TradeRecordRead,
    PriceDistributionBin,
    WatchlistProfileRead,
)

router = APIRouter(prefix="/stocks", tags=["stocks"])
logger = logging.getLogger("uvicorn.error")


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
        _get_or_create_watchlist_item(session, existing.id, current_user.id)
        _try_refresh_created_stock_basic_info(session, existing)
        return existing

    stock = Stock(**payload.model_dump(), user_id=current_user.id)
    session.add(stock)
    session.commit()
    session.refresh(stock)
    _get_or_create_watchlist_item(session, stock.id, current_user.id)
    _try_refresh_created_stock_basic_info(session, stock)
    return stock


@router.get("", response_model=list[StockListItem])
def list_stocks(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stocks = session.exec(
        select(Stock)
        .where(Stock.user_id == current_user.id)
        .order_by(Stock.id.desc())
    ).all()
    if not stocks:
        return []

    watchlist_items = session.exec(
        select(WatchlistItem).where(
            (WatchlistItem.user_id == current_user.id)
            & (WatchlistItem.stock_id.in_([stock.id for stock in stocks if stock.id is not None]))
        )
    ).all()
    watchlist_by_stock_id = {item.stock_id: item for item in watchlist_items}
    return [
        _build_stock_list_item(stock, watchlist_by_stock_id.get(stock.id))
        for stock in stocks
    ]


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
    return _refresh_stock_basic_info_for_stocks(session, stocks)


@router.post("/{stock_id}/basic-info/refresh", response_model=StockBasicInfoRefreshResponse)
def refresh_single_stock_basic_info(
    stock_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stock = _get_user_stock(session, stock_id, current_user.id)
    return _refresh_stock_basic_info_for_stocks(session, [stock])


@router.get("/portfolio", response_model=list[StockPortfolioItem])
def list_portfolio_stocks(
    realtime: bool = True,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    holdings = session.exec(
        select(Holding).where(Holding.user_id == current_user.id)
    ).all()
    trades = session.exec(
        select(TradeRecord).where(TradeRecord.user_id == current_user.id)
    ).all()

    holdings_by_stock_id = {holding.stock_id: holding for holding in holdings}
    trade_counts_by_stock_id: dict[int, int] = {}
    for trade in trades:
        trade_counts_by_stock_id[trade.stock_id] = trade_counts_by_stock_id.get(trade.stock_id, 0) + 1

    stock_ids = {
        holding.stock_id
        for holding in holdings
        if holding.quantity > 0
    } | set(trade_counts_by_stock_id)
    if not stock_ids:
        return []

    stocks = session.exec(
        select(Stock)
        .where((Stock.user_id == current_user.id) & (Stock.id.in_(stock_ids)))
        .order_by(Stock.id.desc())
    ).all()
    realtime_result = (
        _fetch_realtime_quote_index([stock.ts_code for stock in stocks])
        if realtime
        else {"records": []}
    )
    daily_basic_result = _fetch_daily_basic_index([stock.ts_code for stock in stocks])
    quote_by_symbol = {
        _record_symbol(record): record
        for record in realtime_result["records"]
    }
    daily_basic_by_ts_code = daily_basic_result["index"]

    return [
        _build_portfolio_item(
            stock,
            holdings_by_stock_id.get(stock.id),
            trade_counts_by_stock_id.get(stock.id, 0),
            quote_by_symbol.get(stock.symbol),
            daily_basic_by_ts_code.get(stock.ts_code),
        )
        for stock in stocks
    ]


@router.get("/{stock_id}", response_model=StockRead)
def get_stock(
    stock_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stock = _get_user_stock(session, stock_id, current_user.id)
    return stock


@router.get("/{stock_id}/profile", response_model=StockProfileRead)
def get_stock_profile(
    stock_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stock = _get_user_stock(session, stock_id, current_user.id)
    watchlist = _get_or_create_watchlist_item(session, stock.id, current_user.id)
    holding = _get_or_create_holding(session, stock.id, current_user.id)
    holding_history = _list_holding_history(session, stock.id, current_user.id)
    trades = session.exec(
        select(TradeRecord)
        .where(
            (TradeRecord.stock_id == stock.id)
            & (TradeRecord.user_id == current_user.id)
        )
        .order_by(TradeRecord.trade_date.desc(), TradeRecord.id.desc())
    ).all()

    return StockProfileRead(
        stock=stock,
        watchlist=_build_watchlist_profile(watchlist),
        holding=_build_holding_read(holding),
        holding_history=[
            _build_holding_history_read(history)
            for history in holding_history
        ],
        trades=[_build_trade_read(trade) for trade in trades],
    )


@router.put("/{stock_id}/profile", response_model=StockProfileRead)
def update_stock_profile(
    stock_id: int,
    payload: StockProfileUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stock = _get_user_stock(session, stock_id, current_user.id)
    watchlist = _get_or_create_watchlist_item(session, stock.id, current_user.id)
    holding = _get_or_create_holding(session, stock.id, current_user.id)

    watchlist.attention_level = _parse_attention_level(payload.attention_level)
    watchlist.focus_type = _clean_optional_text(payload.focus_type)
    watchlist.price_anchor = payload.price_anchor if payload.price_anchor and payload.price_anchor > 0 else None
    watchlist.reason = _clean_optional_text(payload.reason)
    watchlist.tags = [_normalize_tag(tag) for tag in payload.tags if _normalize_tag(tag)]
    watchlist.note = _clean_optional_text(payload.note)
    watchlist.analysis_report = _clean_optional_text(payload.analysis_report)

    next_holding_values = _normalize_holding_update(payload.holding)
    if _holding_values_have_changes(holding, next_holding_values):
        archived_at = utc_now()
        if _holding_has_changes(holding, next_holding_values):
            session.add(_build_holding_history(holding, archived_at))
        for field_name, value in next_holding_values.items():
            setattr(holding, field_name, value)
        holding.updated_at = archived_at

    session.add(watchlist)
    session.add(holding)
    session.commit()
    return get_stock_profile(stock_id, session, current_user)


@router.post("/{stock_id}/profile/trades", response_model=TradeRecordRead)
def create_stock_trade(
    stock_id: int,
    payload: TradeRecordCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stock = _get_user_stock(session, stock_id, current_user.id)
    trade_type = _parse_trade_type(payload.trade_type)
    trade = TradeRecord(
        user_id=current_user.id,
        stock_id=stock.id,
        trade_type=trade_type,
        trade_date=payload.trade_date,
        price=max(payload.price, 0),
        quantity=max(payload.quantity, 0),
        amount=max(payload.price, 0) * max(payload.quantity, 0),
        fee=max(payload.fee, 0),
        reason=_clean_optional_text(payload.reason),
        note=_clean_optional_text(payload.note),
    )
    session.add(trade)
    session.commit()
    session.refresh(trade)
    return _build_trade_read(trade)


@router.delete("/{stock_id}/profile/trades/{trade_id}")
def delete_stock_trade(
    stock_id: int,
    trade_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stock = _get_user_stock(session, stock_id, current_user.id)
    trade = session.get(TradeRecord, trade_id)
    if not trade or trade.stock_id != stock.id or trade.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Trade record not found")
    session.delete(trade)
    session.commit()
    return {"message": "Deleted"}


@router.get("/{stock_id}/snapshot", response_model=StockSnapshotResponse)
def get_stock_snapshot(
    stock_id: int,
    realtime: bool = True,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    total_start = perf_counter()
    lap_start = total_start
    timings: dict[str, float] = {}

    stock = _get_user_stock(session, stock_id, current_user.id)
    lap_start = _record_timing(timings, "get_stock", lap_start)

    today = date.today()
    start_date = today - timedelta(days=370)
    history_result = provider_manager.call(
        "get_daily_quotes",
        stock.ts_code,
        start_date=start_date,
        end_date=today,
    )
    lap_start = _record_timing(timings, "daily_quotes", lap_start)

    points = _normalize_kline_records(history_result["data"])
    latest_point = points[-1] if points else None
    lap_start = _record_timing(timings, "normalize_kline", lap_start)

    realtime_result = (
        _fetch_realtime_quote(stock.ts_code)
        if realtime
        else {"source": None, "record": None, "errors": []}
    )
    lap_start = _record_timing(timings, "realtime_quote", lap_start)

    quote = _build_quote(
        realtime_result["record"],
        latest_point,
        points,
        _join_sources(realtime_result["source"], history_result["source"]),
    )
    lap_start = _record_timing(timings, "build_quote", lap_start)
    metrics = _build_derived_metrics(stock, quote)
    _record_timing(timings, "build_metrics", lap_start)

    logger.debug(
        "stock_snapshot_timing stock_id=%s ts_code=%s total_ms=%.2f timings_ms=%s "
        "history_source=%s realtime_enabled=%s realtime_source=%s points=%s errors=%s",
        stock_id,
        stock.ts_code,
        (perf_counter() - total_start) * 1000,
        {key: round(value, 2) for key, value in timings.items()},
        history_result["source"],
        realtime,
        realtime_result["source"],
        len(points),
        [*history_result["errors"], *realtime_result["errors"]],
    )

    return StockSnapshotResponse(
        stock=stock,
        quote=quote,
        metrics=metrics,
    )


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


@router.get("/industry-index/{index_code}/trend", response_model=IndustryIndexTrendResponse)
def get_industry_index_trend(
    index_code: str,
    current_user: User = Depends(get_current_user),
):
    del current_user
    normalized_code = index_code.strip().upper()
    if not normalized_code:
        raise HTTPException(status_code=422, detail="index_code is required")

    today = date.today()
    start_date = today - timedelta(days=730)

    basic_result = provider_manager.call("get_index_basic", normalized_code)
    basic_record = _normalize_index_basic_record(
        basic_result["data"][0] if basic_result["data"] else {"ts_code": normalized_code}
    )

    weekly_result = provider_manager.call(
        "get_index_weekly_quotes",
        normalized_code,
        start_date=start_date,
        end_date=today,
    )
    points = _normalize_kline_records(weekly_result["data"])

    return IndustryIndexTrendResponse(
        index=IndustryIndexBasic(**basic_record),
        period="weekly",
        source=_join_sources(basic_result["source"], weekly_result["source"]),
        points=points,
    )


@router.get("/{stock_id}/price-distribution", response_model=StockPriceDistributionResponse)
def get_stock_price_distribution(
    stock_id: int,
    days: int = Query(default=183, ge=30, le=3700),
    bins: int = Query(default=100, ge=10, le=300),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stock = _get_user_stock(session, stock_id, current_user.id)
    today = date.today()
    start_date = today - timedelta(days=days)
    provider_result = provider_manager.call(
        "get_daily_quotes",
        stock.ts_code,
        start_date=start_date,
        end_date=today,
    )
    points = _normalize_kline_records(provider_result["data"])
    holding = session.exec(
        select(Holding).where(
            (Holding.stock_id == stock.id)
            & (Holding.user_id == current_user.id)
        )
    ).first()
    average_cost = (
        holding.average_cost
        if holding is not None and holding.quantity > 0 and holding.average_cost > 0
        else None
    )
    return _build_price_distribution_response(
        stock=stock,
        days=days,
        bins=bins,
        source=provider_result["source"],
        points=points,
        holding_average_cost=average_cost,
    )


@router.get("/{stock_id}/financials", response_model=StockFinancialTrendResponse)
def get_stock_financials(
    stock_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stock = _get_user_stock(session, stock_id, current_user.id)
    today = date.today()
    start_period = date(today.year - 3, 1, 1)
    end_period = date(today.year, 12, 31)
    provider_result = provider_manager.call(
        "get_stock_financials",
        stock.ts_code,
        start_date=start_period,
        end_date=end_period,
    )
    points = _build_financial_trend_points(provider_result["data"])
    return StockFinancialTrendResponse(
        stock=stock,
        source=provider_result["source"],
        start_period=start_period,
        end_period=end_period,
        points=points,
    )


@router.get("/{stock_id}/valuation", response_model=StockValuationResponse)
def get_stock_valuation(
    stock_id: int,
    days: int = Query(default=183, ge=30, le=370),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    stock = _get_user_stock(session, stock_id, current_user.id)
    end_date = date.today()
    start_date = end_date - timedelta(days=days)
    provider_result = provider_manager.call(
        "get_stock_daily_basic",
        [stock.ts_code],
        start_date=start_date,
        end_date=end_date,
    )
    return StockValuationResponse(
        stock=stock,
        source=provider_result["source"],
        start_date=start_date,
        end_date=end_date,
        points=_normalize_valuation_records(provider_result["data"]),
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
    for model in (TradeRecord, Holding, WatchlistItem):
        items = session.exec(
            select(model).where(
                (model.stock_id == stock.id)
                & (model.user_id == current_user.id)
            )
        ).all()
        for item in items:
            session.delete(item)
    session.delete(stock)
    session.commit()
    return {"message": "Deleted"}


def _get_or_create_watchlist_item(
    session: Session,
    stock_id: int,
    user_id: int,
) -> WatchlistItem:
    item = session.exec(
        select(WatchlistItem).where(
            (WatchlistItem.stock_id == stock_id)
            & (WatchlistItem.user_id == user_id)
        )
    ).first()
    if item:
        return item

    item = WatchlistItem(stock_id=stock_id, user_id=user_id)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def _get_or_create_holding(session: Session, stock_id: int, user_id: int) -> Holding:
    holding = session.exec(
        select(Holding).where(
            (Holding.stock_id == stock_id)
            & (Holding.user_id == user_id)
        )
    ).first()
    if holding:
        return holding

    holding = Holding(stock_id=stock_id, user_id=user_id)
    session.add(holding)
    session.commit()
    session.refresh(holding)
    return holding


def _list_holding_history(
    session: Session,
    stock_id: int,
    user_id: int,
) -> list[HoldingHistory]:
    return session.exec(
        select(HoldingHistory)
        .where(
            (HoldingHistory.stock_id == stock_id)
            & (HoldingHistory.user_id == user_id)
        )
        .order_by(HoldingHistory.updated_at.desc(), HoldingHistory.id.desc())
    ).all()


def _normalize_holding_update(payload: Any) -> dict[str, Any]:
    quantity = max(payload.quantity, 0)
    average_cost = max(payload.average_cost, 0)
    return {
        "quantity": quantity,
        "average_cost": average_cost,
        "broker": _clean_optional_text(payload.broker),
        "trade_strategy": _clean_optional_text(payload.trade_strategy),
        "position_note": _clean_optional_text(payload.position_note),
    }


def _holding_has_changes(holding: Holding, next_values: dict[str, Any]) -> bool:
    tracked_fields = ("quantity", "average_cost")
    return any(getattr(holding, field_name) != next_values[field_name] for field_name in tracked_fields)


def _holding_values_have_changes(holding: Holding, next_values: dict[str, Any]) -> bool:
    return any(getattr(holding, field_name) != value for field_name, value in next_values.items())


def _build_holding_history(holding: Holding, archived_at: datetime | None = None) -> HoldingHistory:
    archive_time = archived_at or utc_now()
    return HoldingHistory(
        user_id=holding.user_id,
        stock_id=holding.stock_id,
        holding_id=holding.id,
        quantity=holding.quantity,
        average_cost=holding.average_cost,
        broker=holding.broker,
        trade_strategy=holding.trade_strategy,
        position_note=holding.position_note,
        updated_at=holding.updated_at,
        archived_at=archive_time,
    )


def _build_watchlist_profile(item: WatchlistItem) -> WatchlistProfileRead:
    return WatchlistProfileRead(
        id=item.id,
        attention_level=item.attention_level.value,
        focus_type=item.focus_type,
        price_anchor=item.price_anchor,
        reason=item.reason,
        tags=item.tags,
        note=item.note,
        analysis_report=item.analysis_report,
    )


def _build_holding_read(holding: Holding) -> HoldingRead:
    return HoldingRead(
        id=holding.id,
        quantity=holding.quantity,
        average_cost=holding.average_cost,
        broker=holding.broker,
        trade_strategy=holding.trade_strategy,
        position_note=holding.position_note,
        updated_at=holding.updated_at,
    )


def _build_holding_history_read(history: HoldingHistory) -> HoldingHistoryRead:
    return HoldingHistoryRead(
        id=history.id or 0,
        quantity=history.quantity,
        average_cost=history.average_cost,
        broker=history.broker,
        trade_strategy=history.trade_strategy,
        position_note=history.position_note,
        updated_at=history.updated_at,
        archived_at=history.archived_at,
    )


def _build_trade_read(trade: TradeRecord) -> TradeRecordRead:
    return TradeRecordRead(
        id=trade.id,
        trade_type=trade.trade_type.value,
        trade_date=trade.trade_date,
        price=trade.price,
        quantity=trade.quantity,
        amount=trade.amount,
        fee=trade.fee,
        reason=trade.reason,
        note=trade.note,
        created_at=trade.created_at,
        updated_at=trade.updated_at,
    )


def _parse_attention_level(value: str) -> AttentionLevel:
    try:
        return AttentionLevel(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail="attention_level must be low, medium or high",
        ) from exc


def _parse_trade_type(value: str) -> TradeType:
    try:
        return TradeType(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="trade_type must be buy or sell") from exc


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _normalize_tag(value: str) -> str:
    return value.strip()


def _stock_to_candidate(stock: Stock, exists: bool) -> StockCandidate:
    return StockCandidate(
        id=stock.id,
        ts_code=stock.ts_code,
        symbol=stock.symbol,
        name=stock.name,
        market=stock.market,
        industry=stock.industry,
        sw_l1_code=stock.sw_l1_code,
        sw_l1_name=stock.sw_l1_name,
        sw_l2_code=stock.sw_l2_code,
        sw_l2_name=stock.sw_l2_name,
        sw_l3_code=stock.sw_l3_code,
        sw_l3_name=stock.sw_l3_name,
        area=stock.area,
        list_date=stock.list_date,
        shares_outstanding=stock.shares_outstanding,
        eps_ttm=stock.eps_ttm,
        revenue_ttm=stock.revenue_ttm,
        net_income_ttm=stock.net_income_ttm,
        book_value_per_share=stock.book_value_per_share,
        dividend_per_share=stock.dividend_per_share,
        roe=stock.roe,
        fundamentals_updated_at=stock.fundamentals_updated_at,
        is_active=stock.is_active,
        exists=exists,
    )


def _build_stock_list_item(
    stock: Stock,
    watchlist_item: WatchlistItem | None,
) -> StockListItem:
    return StockListItem(
        id=stock.id,
        ts_code=stock.ts_code,
        symbol=stock.symbol,
        name=stock.name,
        market=stock.market,
        industry=stock.industry,
        sw_l1_code=stock.sw_l1_code,
        sw_l1_name=stock.sw_l1_name,
        sw_l2_code=stock.sw_l2_code,
        sw_l2_name=stock.sw_l2_name,
        sw_l3_code=stock.sw_l3_code,
        sw_l3_name=stock.sw_l3_name,
        area=stock.area,
        list_date=stock.list_date,
        shares_outstanding=stock.shares_outstanding,
        eps_ttm=stock.eps_ttm,
        revenue_ttm=stock.revenue_ttm,
        net_income_ttm=stock.net_income_ttm,
        book_value_per_share=stock.book_value_per_share,
        dividend_per_share=stock.dividend_per_share,
        roe=stock.roe,
        fundamentals_updated_at=stock.fundamentals_updated_at,
        is_active=stock.is_active,
        created_at=stock.created_at,
        updated_at=stock.updated_at,
        attention_level=(watchlist_item.attention_level.value if watchlist_item else "medium"),
        focus_type=watchlist_item.focus_type if watchlist_item else None,
    )


def _build_portfolio_item(
    stock: Stock,
    holding: Holding | None,
    trade_count: int,
    realtime: dict[str, Any] | None,
    market_data: dict[str, Any] | None = None,
) -> StockPortfolioItem:
    quantity = holding.quantity if holding else 0
    average_cost = holding.average_cost if holding else 0
    current_price = _first_float(realtime, "最新价", "price", "close")
    if current_price is None:
        current_price = _first_float(market_data, "close", "最新价", "price")

    change_percent = _first_float(realtime, "涨跌幅", "pct_chg", "change_percent")
    if change_percent is None:
        change_percent = _first_float(market_data, "pct_chg", "涨跌幅", "change_percent")
    profit_loss = (
        (current_price - average_cost) * quantity
        if current_price is not None and quantity > 0
        else None
    )
    profit_loss_pct = (
        ((current_price - average_cost) / average_cost) * 100
        if current_price is not None and quantity > 0 and average_cost > 0
        else None
    )

    return StockPortfolioItem(
        id=stock.id,
        ts_code=stock.ts_code,
        symbol=stock.symbol,
        name=stock.name,
        market=stock.market,
        industry=stock.industry,
        sw_l1_code=stock.sw_l1_code,
        sw_l1_name=stock.sw_l1_name,
        sw_l2_code=stock.sw_l2_code,
        sw_l2_name=stock.sw_l2_name,
        sw_l3_code=stock.sw_l3_code,
        sw_l3_name=stock.sw_l3_name,
        area=stock.area,
        list_date=stock.list_date,
        shares_outstanding=stock.shares_outstanding,
        eps_ttm=stock.eps_ttm,
        revenue_ttm=stock.revenue_ttm,
        net_income_ttm=stock.net_income_ttm,
        book_value_per_share=stock.book_value_per_share,
        dividend_per_share=stock.dividend_per_share,
        roe=stock.roe,
        fundamentals_updated_at=stock.fundamentals_updated_at,
        is_active=stock.is_active,
        created_at=stock.created_at,
        updated_at=stock.updated_at,
        holding_id=holding.id if holding else None,
        quantity=quantity,
        average_cost=average_cost,
        current_price=current_price,
        change_percent=change_percent,
        profit_loss=profit_loss,
        profit_loss_pct=profit_loss_pct,
        broker=holding.broker if holding else None,
        trade_strategy=holding.trade_strategy if holding else None,
        trade_count=trade_count,
        is_past_holding=trade_count > 0 and quantity <= 0,
    )


def _record_timing(timings: dict[str, float], label: str, started_at: float) -> float:
    now = perf_counter()
    timings[label] = (now - started_at) * 1000
    return now


def _get_user_stock(session: Session, stock_id: int, user_id: int) -> Stock:
    stock = session.get(Stock, stock_id)
    if not stock or stock.user_id != user_id:
        raise HTTPException(status_code=404, detail="Stock not found")
    return stock


def _try_refresh_created_stock_basic_info(session: Session, stock: Stock) -> None:
    try:
        _refresh_stock_basic_info_for_stocks(session, [stock])
        session.refresh(stock)
    except Exception as exc:  # noqa: BLE001 - creating a watchlist item should still succeed
        logger.warning("Failed to refresh created stock basic info for %s: %s", stock.ts_code, exc)


def _refresh_stock_basic_info_for_stocks(
    session: Session,
    stocks: list[Stock],
) -> StockBasicInfoRefreshResponse:
    try:
        provider_result = provider_manager.call("get_stock_basic")
    except Exception as exc:  # noqa: BLE001 - keep the response shape consistent with optional providers
        provider_result = {
            "source": None,
            "data": [],
            "errors": [{"source": "stock_basic", "error": str(exc)}],
        }

    basic_index = _build_stock_basic_index(provider_result["data"])
    daily_basic_result = _fetch_daily_basic_index([stock.ts_code for stock in stocks])
    sw_industry_result = _fetch_sw_industry_index([stock.ts_code for stock in stocks])

    updated = 0
    unchanged = 0
    missing = 0
    now = utc_now()

    for stock in stocks:
        basic = basic_index.get(stock.ts_code) or basic_index.get(stock.symbol)
        changed = False
        has_basic_info = basic is not None
        if basic:
            changed = _apply_stock_basic_info(stock, basic)

        daily_basic = daily_basic_result["index"].get(stock.ts_code)
        if daily_basic:
            changed = _apply_stock_fundamentals(stock, daily_basic) or changed

        sw_industry = sw_industry_result["index"].get(stock.ts_code)
        if sw_industry:
            changed = _apply_stock_sw_industry(stock, sw_industry) or changed

        if changed:
            stock.updated_at = now
            session.add(stock)
            updated += 1
        elif has_basic_info or daily_basic or sw_industry:
            unchanged += 1
        else:
            missing += 1

    if updated:
        session.commit()

    return StockBasicInfoRefreshResponse(
        source=_join_sources(
            provider_result["source"],
            daily_basic_result["source"],
            sw_industry_result["source"],
        ),
        total=len(stocks),
        updated=updated,
        unchanged=unchanged,
        missing=missing,
        errors=[
            *provider_result["errors"],
            *daily_basic_result["errors"],
            *sw_industry_result["errors"],
        ],
    )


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


def _build_price_distribution_response(
    stock: Stock,
    days: int,
    bins: int,
    source: str,
    points: list[KlinePoint],
    holding_average_cost: float | None,
) -> StockPriceDistributionResponse:
    valid_points = [
        point
        for point in points
        if point.high is not None and point.low is not None and point.high >= point.low
    ]
    if not valid_points:
        return StockPriceDistributionResponse(
            stock=stock,
            days=days,
            bins=bins,
            source=source,
            trade_days=0,
            holding_average_cost=holding_average_cost,
            bins_data=[],
        )

    min_price = min(point.low for point in valid_points)
    max_price = max(point.high for point in valid_points)
    if min_price == max_price:
        return StockPriceDistributionResponse(
            stock=stock,
            days=days,
            bins=1,
            source=source,
            trade_days=len(valid_points),
            min_price=min_price,
            max_price=max_price,
            bin_width=0,
            holding_average_cost=holding_average_cost,
            bins_data=[
                PriceDistributionBin(
                    index=0,
                    price_start=min_price,
                    price_end=max_price,
                    price_mid=min_price,
                    value=float(len(valid_points)),
                    percent=100,
                )
            ],
        )

    bin_width = (max_price - min_price) / bins
    values = [0.0 for _ in range(bins)]
    for point in valid_points:
        start_index = _price_to_bin_index(point.low, min_price, bin_width, bins)
        end_index = _price_to_bin_index(point.high, min_price, bin_width, bins)
        covered_count = end_index - start_index + 1
        if covered_count <= 0:
            continue
        increment = 1 / covered_count
        for index in range(start_index, end_index + 1):
            values[index] += increment

    total_value = sum(values)
    bins_data = [
        PriceDistributionBin(
            index=index,
            price_start=min_price + bin_width * index,
            price_end=min_price + bin_width * (index + 1),
            price_mid=min_price + bin_width * (index + 0.5),
            value=value,
            percent=(value / total_value * 100) if total_value > 0 else 0,
        )
        for index, value in enumerate(values)
    ]

    return StockPriceDistributionResponse(
        stock=stock,
        days=days,
        bins=bins,
        source=source,
        trade_days=len(valid_points),
        min_price=min_price,
        max_price=max_price,
        bin_width=bin_width,
        holding_average_cost=holding_average_cost,
        bins_data=bins_data,
    )


def _price_to_bin_index(price: float, min_price: float, bin_width: float, bins: int) -> int:
    if bin_width <= 0:
        return 0
    return min(max(int((price - min_price) / bin_width), 0), bins - 1)


def _build_financial_trend_points(records: list[dict[str, Any]]) -> list[FinancialTrendPoint]:
    records_by_period: dict[date, dict[str, Any]] = {}
    for record in records:
        period = _parse_date(record.get("end_date") or record.get("period"))
        if period is None or period.month not in {3, 6, 9, 12}:
            continue
        existing = records_by_period.get(period, {})
        records_by_period[period] = {**existing, **record}

    points: list[FinancialTrendPoint] = []
    for period in sorted(records_by_period):
        record = records_by_period[period]
        previous_period = _previous_quarter_period(period)
        previous_record = records_by_period.get(previous_period) if previous_period else None

        revenue_cumulative = _first_float(record, "total_revenue", "revenue")
        net_profit_cumulative = _to_float(record.get("n_income_attr_p"))
        operating_cashflow_cumulative = _to_float(record.get("n_cashflow_act"))
        free_cashflow_cumulative = _to_float(record.get("free_cashflow"))
        total_assets = _to_float(record.get("total_assets"))
        total_liabilities = _to_float(record.get("total_liab"))

        points.append(
            FinancialTrendPoint(
                period=period,
                quarter=_quarter_label(period),
                revenue=_quarter_value(
                    revenue_cumulative,
                    _first_float(previous_record, "total_revenue", "revenue"),
                    period,
                ),
                net_profit=_quarter_value(
                    net_profit_cumulative,
                    _to_float(previous_record.get("n_income_attr_p")) if previous_record else None,
                    period,
                ),
                revenue_yoy=_first_float(record, "q_gr_yoy", "q_sales_yoy"),
                net_profit_yoy=_first_float(record, "q_netprofit_yoy", "q_profit_yoy"),
                gross_margin=_to_float(record.get("grossprofit_margin")),
                net_margin=_to_float(record.get("netprofit_margin")),
                roe=_to_float(record.get("roe")),
                operating_cashflow=_quarter_value(
                    operating_cashflow_cumulative,
                    _to_float(previous_record.get("n_cashflow_act")) if previous_record else None,
                    period,
                ),
                free_cashflow=_quarter_value(
                    free_cashflow_cumulative,
                    _to_float(previous_record.get("free_cashflow")) if previous_record else None,
                    period,
                ),
                debt_to_assets=_to_float(record.get("debt_to_assets"))
                or (
                    total_liabilities / total_assets * 100
                    if total_assets not in (None, 0) and total_liabilities is not None
                    else None
                ),
                cash=_to_float(record.get("money_cap")),
                total_liabilities=total_liabilities,
                total_assets=total_assets,
                equity=_to_float(record.get("total_hldr_eqy_exc_min_int")),
                announcement_date=_parse_date(record.get("f_ann_date") or record.get("ann_date")),
            )
        )
    return points


def _previous_quarter_period(period: date) -> date | None:
    if period.month == 3:
        return None
    previous_month = {6: 3, 9: 6, 12: 9}.get(period.month)
    if previous_month is None:
        return None
    previous_day = {3: 31, 6: 30, 9: 30}.get(previous_month)
    if previous_day is None:
        return None
    return date(period.year, previous_month, previous_day)


def _quarter_value(
    cumulative_value: float | None,
    previous_cumulative_value: float | None,
    period: date,
) -> float | None:
    if cumulative_value is None:
        return None
    if period.month == 3:
        return cumulative_value
    if previous_cumulative_value is None:
        return None
    return cumulative_value - previous_cumulative_value


def _quarter_label(period: date) -> str:
    quarter = {3: "Q1", 6: "Q2", 9: "Q3", 12: "Q4"}.get(period.month, "")
    return f"{period.year}{quarter}"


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
        "sw_l1_code": _clean_optional(record.get("sw_l1_code") or record.get("l1_code")),
        "sw_l1_name": _clean_optional(record.get("sw_l1_name") or record.get("l1_name")),
        "sw_l2_code": _clean_optional(record.get("sw_l2_code") or record.get("l2_code")),
        "sw_l2_name": _clean_optional(record.get("sw_l2_name") or record.get("l2_name")),
        "sw_l3_code": _clean_optional(record.get("sw_l3_code") or record.get("l3_code")),
        "sw_l3_name": _clean_optional(record.get("sw_l3_name") or record.get("l3_name")),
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

    for field in (
        "name",
        "symbol",
        "industry",
        "sw_l1_code",
        "sw_l1_name",
        "sw_l2_code",
        "sw_l2_name",
        "sw_l3_code",
        "sw_l3_name",
        "area",
        "list_date",
    ):
        value = basic.get(field)
        if value is not None and getattr(stock, field) != value:
            setattr(stock, field, value)
            changed = True

    market = basic.get("market")
    if market is not None and stock.market != market:
        stock.market = market
        changed = True

    return changed


def _fetch_sw_industry_index(ts_codes: list[str]) -> dict[str, Any]:
    if not ts_codes:
        return {"source": None, "index": {}, "errors": []}
    try:
        result = provider_manager.call("get_stock_industry_classification", ts_codes)
    except Exception as exc:  # noqa: BLE001 - industry classification should not block refresh
        return {
            "source": None,
            "index": {},
            "errors": [{"source": "sw_industry", "error": str(exc)}],
        }

    index: dict[str, dict[str, Any]] = {}
    for record in result["data"]:
        sw_industry = _normalize_sw_industry_record(record)
        ts_code = sw_industry.get("ts_code")
        if ts_code:
            index[ts_code] = sw_industry
    return {"source": result["source"], "index": index, "errors": result["errors"]}


def _normalize_sw_industry_record(record: dict[str, Any]) -> dict[str, Any]:
    ts_code = _clean_optional(record.get("ts_code"))
    return {
        "ts_code": ts_code.upper() if ts_code else None,
        "sw_l1_code": _clean_optional(record.get("sw_l1_code") or record.get("l1_code")),
        "sw_l1_name": _clean_optional(record.get("sw_l1_name") or record.get("l1_name")),
        "sw_l2_code": _clean_optional(record.get("sw_l2_code") or record.get("l2_code")),
        "sw_l2_name": _clean_optional(record.get("sw_l2_name") or record.get("l2_name")),
        "sw_l3_code": _clean_optional(record.get("sw_l3_code") or record.get("l3_code")),
        "sw_l3_name": _clean_optional(record.get("sw_l3_name") or record.get("l3_name")),
    }


def _normalize_index_basic_record(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "ts_code": str(record.get("ts_code") or "").strip().upper(),
        "name": _clean_optional(record.get("name")),
        "fullname": _clean_optional(record.get("fullname")),
        "market": _clean_optional(record.get("market")),
        "publisher": _clean_optional(record.get("publisher")),
        "index_type": _clean_optional(record.get("index_type")),
        "category": _clean_optional(record.get("category")),
        "base_date": _parse_date(record.get("base_date")),
        "base_point": _to_float(record.get("base_point")),
        "list_date": _parse_date(record.get("list_date")),
        "weight_rule": _clean_optional(record.get("weight_rule")),
        "desc": _clean_optional(record.get("desc")),
        "exp_date": _parse_date(record.get("exp_date")),
    }


def _apply_stock_sw_industry(stock: Stock, sw_industry: dict[str, Any]) -> bool:
    changed = False
    for field in (
        "sw_l1_code",
        "sw_l1_name",
        "sw_l2_code",
        "sw_l2_name",
        "sw_l3_code",
        "sw_l3_name",
    ):
        value = sw_industry.get(field)
        if value is not None and getattr(stock, field) != value:
            setattr(stock, field, value)
            changed = True
    return changed


def _fetch_daily_basic_index(ts_codes: list[str]) -> dict[str, Any]:
    if not ts_codes:
        return {"source": None, "index": {}, "errors": []}
    try:
        result = provider_manager.call("get_stock_daily_basic", ts_codes)
    except Exception as exc:  # noqa: BLE001 - fundamentals are additive data
        return {"source": None, "index": {}, "errors": [{"source": "daily_basic", "error": str(exc)}]}

    index: dict[str, dict[str, Any]] = {}
    for record in result["data"]:
        ts_code = str(record.get("ts_code") or "").strip().upper()
        if not ts_code:
            continue
        existing = index.get(ts_code)
        if existing is None or str(record.get("trade_date") or "") > str(existing.get("trade_date") or ""):
            index[ts_code] = record
    return {"source": result["source"], "index": index, "errors": result["errors"]}


def _normalize_valuation_records(records: list[dict[str, Any]]) -> list[StockValuationPoint]:
    points: list[StockValuationPoint] = []
    for record in records:
        trade_date = _parse_date(record.get("trade_date"))
        if trade_date is None:
            continue
        points.append(
            StockValuationPoint(
                trade_date=trade_date,
                pe_ttm=_to_float(record.get("pe_ttm")),
                pb=_to_float(record.get("pb")),
                dv_ttm=_to_float(record.get("dv_ttm")),
                pe=_to_float(record.get("pe")),
                ps=_to_float(record.get("ps")),
                dv_ratio=_to_float(record.get("dv_ratio")),
            )
        )
    return sorted(points, key=lambda point: point.trade_date)


def _apply_stock_fundamentals(stock: Stock, daily_basic: dict[str, Any]) -> bool:
    close = _to_float(daily_basic.get("close"))
    total_share = _to_float(daily_basic.get("total_share"))
    total_mv = _to_float(daily_basic.get("total_mv"))
    pe_ttm = _to_float(daily_basic.get("pe_ttm"))
    pb = _to_float(daily_basic.get("pb"))
    ps_ttm = _to_float(daily_basic.get("ps_ttm") or daily_basic.get("ps"))
    dv_ttm = _to_float(daily_basic.get("dv_ttm") or daily_basic.get("dv_ratio"))

    values = {
        "shares_outstanding": total_share * 10_000 if total_share is not None else None,
        "eps_ttm": _safe_div(close, pe_ttm),
        "book_value_per_share": _safe_div(close, pb),
        "dividend_per_share": close * dv_ttm / 100 if close is not None and dv_ttm is not None else None,
        "revenue_ttm": _safe_div(total_mv * 10_000, ps_ttm) if total_mv is not None else None,
    }
    if values["eps_ttm"] is not None and values["shares_outstanding"] is not None:
        values["net_income_ttm"] = values["eps_ttm"] * values["shares_outstanding"]
    else:
        values["net_income_ttm"] = None

    changed = False
    for field, value in values.items():
        if value is not None and getattr(stock, field) != value:
            setattr(stock, field, value)
            changed = True

    trade_date = _parse_date(daily_basic.get("trade_date"))
    if trade_date is not None:
        updated_at = datetime.combine(trade_date, datetime.min.time())
        if stock.fundamentals_updated_at != updated_at:
            stock.fundamentals_updated_at = updated_at
            changed = True

    return changed


def _fetch_realtime_quote(ts_code: str) -> dict[str, Any]:
    try:
        result = provider_manager.call("get_realtime_quotes", [ts_code])
    except Exception as exc:  # noqa: BLE001 - daily kline fallback can still render the page
        return {"source": None, "record": None, "errors": [{"source": "realtime", "error": str(exc)}]}
    return {
        "source": result["source"],
        "record": result["data"][0] if result["data"] else None,
        "errors": result["errors"],
    }


def _fetch_realtime_quote_index(ts_codes: list[str]) -> dict[str, Any]:
    if not ts_codes:
        return {"source": None, "records": [], "errors": []}
    try:
        result = provider_manager.call("get_realtime_quotes", ts_codes)
    except Exception as exc:  # noqa: BLE001 - stored holding data can still render the page
        return {"source": None, "records": [], "errors": [{"source": "realtime", "error": str(exc)}]}
    return {
        "source": result["source"],
        "records": result["data"],
        "errors": result["errors"],
    }


def _build_quote(
    realtime: dict[str, Any] | None,
    latest_point: KlinePoint | None,
    points: list[KlinePoint],
    source: str,
) -> StockQuote:
    price = _first_float(realtime, "最新价", "price", "close")
    previous_close = _first_float(realtime, "昨收", "pre_close", "previous_close")
    open_price = _first_float(realtime, "今开", "open")
    day_high = _first_float(realtime, "最高", "high")
    day_low = _first_float(realtime, "最低", "low")
    change = _first_float(realtime, "涨跌额", "change")
    change_percent = _first_float(realtime, "涨跌幅", "pct_chg", "change_percent")
    volume = _first_float(realtime, "成交量", "volume", "vol")
    amount = _first_float(realtime, "成交额", "amount")

    if latest_point is not None:
        price = price if price is not None else latest_point.close
        open_price = open_price if open_price is not None else latest_point.open
        day_high = day_high if day_high is not None else latest_point.high
        day_low = day_low if day_low is not None else latest_point.low
        volume = volume if volume is not None else latest_point.volume
        amount = amount if amount is not None else latest_point.amount
        change_percent = change_percent if change_percent is not None else latest_point.pct_chg

    if change is None and price is not None and previous_close is not None:
        change = price - previous_close
    if change_percent is None and change is not None and previous_close not in (None, 0):
        change_percent = change / previous_close * 100

    highs = [point.high for point in points if point.high is not None]
    lows = [point.low for point in points if point.low is not None]

    return StockQuote(
        price=price,
        change=change,
        change_percent=change_percent,
        previous_close=previous_close,
        open=open_price,
        day_high=day_high,
        day_low=day_low,
        volume=volume,
        amount=amount,
        fifty_two_week_high=max(highs) if highs else None,
        fifty_two_week_low=min(lows) if lows else None,
        trade_date=latest_point.trade_date if latest_point else None,
        source=source,
    )


def _build_derived_metrics(stock: Stock, quote: StockQuote) -> StockDerivedMetrics:
    price = quote.price
    market_cap = (
        price * stock.shares_outstanding
        if price is not None and stock.shares_outstanding is not None
        else None
    )
    return StockDerivedMetrics(
        market_cap=market_cap,
        pe_ttm=_safe_div(price, stock.eps_ttm),
        pb_ratio=_safe_div(price, stock.book_value_per_share),
        ps_ratio=_safe_div(market_cap, stock.revenue_ttm),
        dividend_yield=(
            stock.dividend_per_share / price * 100
            if stock.dividend_per_share is not None and price not in (None, 0)
            else None
        ),
    )


def _record_symbol(record: dict[str, Any]) -> str:
    value = record.get("symbol") or record.get("code") or record.get("代码")
    return _normalize_realtime_symbol(value)


def _normalize_realtime_symbol(value: Any) -> str:
    text = str(value or "").strip().lower()
    for prefix in ("sh", "sz", "bj"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    return text.zfill(6) if text.isdigit() else text.upper()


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


def _first_float(record: dict[str, Any] | None, *keys: str) -> float | None:
    if not record:
        return None
    for key in keys:
        value = _to_float(record.get(key))
        if value is not None:
            return value
    return None


def _safe_div(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator in (None, 0):
        return None
    return numerator / denominator


def _join_sources(*sources: str | None) -> str:
    return "+".join(source for source in sources if source) or "unavailable"
