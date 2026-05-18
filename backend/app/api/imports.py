from datetime import date, datetime
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlmodel import Session, select

from app.ai.import_service import BrokerScreenshotAiService
from app.api.deps import get_current_user
from app.api.stocks import _find_existing_stock, _match_stock_record, _normalize_stock_record
from app.core.database import get_session
from app.models import Holding, HoldingHistory, Stock, TradeRecord, User
from app.models.base import utc_now
from app.models.enums import TradeType
from app.providers.manager import provider_manager
from app.schemas.imports import (
    BrokerScreenshotApplyRequest,
    BrokerScreenshotApplyResponse,
    BrokerScreenshotRecognizeResponse,
    HoldingImportRow,
    ImportStockRef,
    TradeImportRow,
)

router = APIRouter(prefix="/imports", tags=["imports"])


@router.post("/broker-screenshot/recognize", response_model=BrokerScreenshotRecognizeResponse)
async def recognize_broker_screenshot(
    import_type: str = Form(...),
    stock_id: int | None = Form(default=None),
    broker: str | None = Form(default=None),
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    normalized_type = _parse_import_type(import_type)
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=422, detail="请上传图片文件")

    target_stock = _get_target_stock(session, stock_id, current_user.id) if stock_id else None
    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(status_code=422, detail="图片文件为空")

    stock_context = (
        f"用户指定股票：{target_stock.name}，代码 {target_stock.ts_code}。"
        if target_stock
        else None
    )
    ai_result = await BrokerScreenshotAiService().recognize(
        image_bytes=image_bytes,
        content_type=file.content_type,
        import_type=normalized_type,
        stock_context=stock_context,
        broker_context=(f"用户提供券商名称：{broker.strip()}。" if broker and broker.strip() else None),
    )
    stock_cache = StockResolveCache()

    if normalized_type == "holding":
        holdings = [
            _build_holding_row(row, index, session, current_user.id, stock_cache, create_missing_stock=False)
            for index, row in enumerate(ai_result.get("holdings") or [])
            if isinstance(row, dict)
        ]
        normalized_broker = _clean_text(broker) or _clean_text(ai_result.get("broker_hint"))
        if normalized_broker:
            holdings = [row.model_copy(update={"broker": normalized_broker}) for row in holdings]
        return BrokerScreenshotRecognizeResponse(
            import_type=normalized_type,
            broker_hint=normalized_broker,
            holdings=holdings,
            warnings=_normalize_warnings(ai_result.get("warnings")),
        )

    trades = [
        _build_trade_row(
            row,
            index,
            session,
            current_user.id,
            stock_cache,
            target_stock,
            create_missing_stock=False,
        )
        for index, row in enumerate(ai_result.get("trades") or [])
        if isinstance(row, dict)
    ]
    return BrokerScreenshotRecognizeResponse(
        import_type=normalized_type,
        broker_hint=_clean_text(ai_result.get("broker_hint")),
        trades=trades,
        warnings=_normalize_warnings(ai_result.get("warnings")),
    )


@router.post("/broker-screenshot/apply", response_model=BrokerScreenshotApplyResponse)
def apply_broker_screenshot_import(
    payload: BrokerScreenshotApplyRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    normalized_type = _parse_import_type(payload.import_type)
    stock_cache = StockResolveCache()
    imported = 0
    skipped = 0
    warnings: list[str] = []

    if normalized_type == "holding":
        result_rows: list[HoldingImportRow] = []
        for index, payload_row in enumerate(payload.holdings):
            row = _build_holding_row(
                payload_row.model_dump(),
                index,
                session,
                current_user.id,
                stock_cache,
                create_missing_stock=True,
            )
            if not row.importable or not row.stock or not row.stock.id:
                skipped += 1
                result_rows.append(row)
                continue
            stock = session.get(Stock, row.stock.id)
            if not stock or stock.user_id != current_user.id:
                row.importable = False
                row.skip_reason = "股票不存在，未导入"
                skipped += 1
                result_rows.append(row)
                continue
            holding = _get_or_create_holding(session, stock.id, current_user.id)
            if holding.quantity == row.quantity and holding.average_cost == row.average_cost:
                row.importable = False
                row.skip_reason = "持仓数量和平均价格未变化，未导入"
                skipped += 1
                result_rows.append(row)
                continue
            _update_holding_from_row(session, holding, row)
            imported += 1
            result_rows.append(row)
        session.commit()
        return BrokerScreenshotApplyResponse(
            imported=imported,
            skipped=skipped,
            holdings=result_rows,
            warnings=warnings,
        )

    result_trades: list[TradeImportRow] = []
    for index, payload_row in enumerate(payload.trades):
        row = _build_trade_row(
            payload_row.model_dump(),
            index,
            session,
            current_user.id,
            stock_cache,
            create_missing_stock=True,
        )
        if not row.importable or not row.stock or not row.stock.id:
            skipped += 1
            result_trades.append(row)
            continue
        stock = session.get(Stock, row.stock.id)
        if not stock or stock.user_id != current_user.id:
            row.importable = False
            row.skip_reason = "股票不存在，未导入"
            skipped += 1
            result_trades.append(row)
            continue
        if _trade_date_exists(session, stock.id, current_user.id, row.trade_date):
            row.importable = False
            row.skip_reason = "该股票交易日期已存在记录，未导入"
            skipped += 1
            result_trades.append(row)
            continue
        trade = TradeRecord(
            user_id=current_user.id,
            stock_id=stock.id,
            trade_type=TradeType(row.trade_type),
            trade_date=row.trade_date,
            price=row.price or 0,
            quantity=row.quantity or 0,
            amount=row.amount or (row.price or 0) * (row.quantity or 0),
            fee=row.fee,
            reason=_clean_text(row.reason),
            note=_clean_text(row.note),
        )
        session.add(trade)
        imported += 1
        result_trades.append(row)
    session.commit()
    return BrokerScreenshotApplyResponse(
        imported=imported,
        skipped=skipped,
        trades=result_trades,
        warnings=warnings,
    )


class StockResolveCache:
    def __init__(self) -> None:
        self.basic_records: list[dict[str, Any]] | None = None
        self.errors: list[str] = []


def _parse_import_type(value: str) -> str:
    normalized = value.strip().lower()
    if normalized not in {"holding", "trade"}:
        raise HTTPException(status_code=422, detail="import_type must be holding or trade")
    return normalized


def _get_target_stock(session: Session, stock_id: int, user_id: int) -> Stock:
    stock = session.get(Stock, stock_id)
    if not stock or stock.user_id != user_id:
        raise HTTPException(status_code=404, detail="Stock not found")
    return stock


def _build_holding_row(
    raw: dict[str, Any],
    index: int,
    session: Session,
    user_id: int,
    stock_cache: StockResolveCache,
    create_missing_stock: bool,
) -> HoldingImportRow:
    warnings = _normalize_warnings(raw.get("warnings"))
    stock = _stock_ref_from_payload(session, user_id, raw.get("stock")) or _resolve_stock_ref(
        session,
        user_id,
        raw.get("stock_code"),
        raw.get("stock_name"),
        stock_cache,
        create_missing_stock,
    )
    if stock and not stock.matched:
        warnings.append("未匹配到系统内股票，确认导入前需先在关注池添加该股票")

    quantity = _to_int(raw.get("quantity"))
    average_cost = _to_float(raw.get("average_cost"))
    row = HoldingImportRow(
        row_id=str(raw.get("row_id") or uuid4()),
        raw_text=_clean_text(raw.get("raw_text")),
        stock_code=_clean_text(raw.get("stock_code")),
        stock_name=_clean_text(raw.get("stock_name")),
        quantity=quantity,
        average_cost=average_cost,
        broker=_clean_text(raw.get("broker")),
        confidence=_clamp_confidence(raw.get("confidence")),
        stock=stock,
        warnings=warnings,
    )
    row.importable = bool(stock and stock.matched and quantity is not None and average_cost is not None)
    row.skip_reason = _holding_skip_reason(row, session, user_id)
    if row.skip_reason:
        row.importable = False
    if index >= 0 and row.confidence < 0.65:
        row.warnings.append("识别置信度偏低，请核对")
    return row


def _build_trade_row(
    raw: dict[str, Any],
    index: int,
    session: Session,
    user_id: int,
    stock_cache: StockResolveCache,
    target_stock: Stock | None = None,
    create_missing_stock: bool = False,
) -> TradeImportRow:
    warnings = _normalize_warnings(raw.get("warnings"))
    stock = _stock_ref_from_stock(target_stock) if target_stock else _stock_ref_from_payload(
        session,
        user_id,
        raw.get("stock"),
    )
    if stock is None:
        stock = _resolve_stock_ref(
            session,
            user_id,
            raw.get("stock_code"),
            raw.get("stock_name"),
            stock_cache,
            create_missing_stock,
        )
    elif raw.get("stock_code") and raw.get("stock_code") not in {target_stock.symbol, target_stock.ts_code}:
        warnings.append("截图行股票代码与用户选择股票不完全一致，请核对")

    trade_type = _normalize_trade_type(raw.get("trade_type"))
    trade_date = _to_date(raw.get("trade_date"))
    price = _to_float(raw.get("price"))
    quantity = _to_int(raw.get("quantity"))
    row = TradeImportRow(
        row_id=str(raw.get("row_id") or uuid4()),
        raw_text=_clean_text(raw.get("raw_text")),
        stock_code=_clean_text(raw.get("stock_code")),
        stock_name=_clean_text(raw.get("stock_name")),
        trade_type=trade_type,
        trade_date=trade_date,
        price=price,
        quantity=quantity,
        amount=_to_float(raw.get("amount")),
        fee=_to_float(raw.get("fee")) or 0,
        reason=_clean_text(raw.get("reason")),
        note=_clean_text(raw.get("note")),
        broker=_clean_text(raw.get("broker")),
        confidence=_clamp_confidence(raw.get("confidence")),
        stock=stock,
        warnings=warnings,
    )
    row.importable = bool(
        stock and stock.matched and trade_type in {"buy", "sell"} and trade_date and price is not None and quantity
    )
    row.skip_reason = _trade_skip_reason(row, session, user_id)
    if row.skip_reason:
        row.importable = False
    if index >= 0 and row.confidence < 0.65:
        row.warnings.append("识别置信度偏低，请核对")
    return row


def _resolve_stock_ref(
    session: Session,
    user_id: int,
    stock_code: Any,
    stock_name: Any,
    stock_cache: StockResolveCache,
    create_missing_stock: bool,
) -> ImportStockRef | None:
    query = _clean_text(stock_code) or _clean_text(stock_name)
    if not query:
        return ImportStockRef(matched=False)

    existing = _find_existing_stock(session, query, user_id)
    if existing:
        return _stock_ref_from_stock(existing)

    try:
        if stock_cache.basic_records is None:
            stock_cache.basic_records = provider_manager.call("get_stock_basic")["data"]
        matched = _match_stock_record(query, stock_cache.basic_records)
        if not matched:
            return ImportStockRef(ts_code=_clean_text(stock_code), name=_clean_text(stock_name), matched=False)
        stock_data = _normalize_stock_record(matched)
        if not create_missing_stock:
            return ImportStockRef(
                ts_code=stock_data["ts_code"],
                symbol=stock_data["symbol"],
                name=stock_data["name"],
                matched=True,
            )
        stock = Stock(**stock_data, user_id=user_id)
        session.add(stock)
        session.commit()
        session.refresh(stock)
        return _stock_ref_from_stock(stock, created=True)
    except Exception:  # noqa: BLE001 - provider/model data can be partial, row warnings handle it
        return ImportStockRef(ts_code=_clean_text(stock_code), name=_clean_text(stock_name), matched=False)


def _stock_ref_from_stock(stock: Stock | None, created: bool = False) -> ImportStockRef | None:
    if stock is None:
        return None
    return ImportStockRef(
        id=stock.id,
        ts_code=stock.ts_code,
        symbol=stock.symbol,
        name=stock.name,
        matched=True,
        created=created,
    )


def _stock_ref_from_payload(session: Session, user_id: int, value: Any) -> ImportStockRef | None:
    if not isinstance(value, dict):
        return None
    stock_id = value.get("id")
    if not stock_id:
        return None
    stock = session.get(Stock, stock_id)
    if not stock or stock.user_id != user_id:
        return None
    return _stock_ref_from_stock(stock)


def _holding_skip_reason(row: HoldingImportRow, session: Session, user_id: int) -> str | None:
    if not row.stock or not row.stock.matched:
        return "未匹配股票，未导入"
    if row.quantity is None or row.average_cost is None:
        return "缺少持仓数量或平均价格，未导入"
    if not row.stock.id:
        return None
    holding = session.exec(
        select(Holding).where((Holding.stock_id == row.stock.id) & (Holding.user_id == user_id))
    ).first()
    if holding and holding.quantity == row.quantity and holding.average_cost == row.average_cost:
        return "持仓数量和平均价格未变化，未导入"
    return None


def _trade_skip_reason(row: TradeImportRow, session: Session, user_id: int) -> str | None:
    if not row.stock or not row.stock.matched:
        return "未匹配股票，未导入"
    if row.trade_type not in {"buy", "sell"}:
        return "缺少买卖方向，未导入"
    if row.trade_date is None:
        return "缺少交易日期，未导入"
    if row.price is None or not row.quantity:
        return "缺少成交价格或数量，未导入"
    if row.stock.id and _trade_date_exists(session, row.stock.id, user_id, row.trade_date):
        return "该股票交易日期已存在记录，未导入"
    return None


def _trade_date_exists(session: Session, stock_id: int, user_id: int, trade_date: date | None) -> bool:
    if trade_date is None:
        return False
    return bool(
        session.exec(
            select(TradeRecord).where(
                (TradeRecord.stock_id == stock_id)
                & (TradeRecord.user_id == user_id)
                & (TradeRecord.trade_date == trade_date)
            )
        ).first()
    )


def _get_or_create_holding(session: Session, stock_id: int, user_id: int) -> Holding:
    holding = session.exec(
        select(Holding).where((Holding.stock_id == stock_id) & (Holding.user_id == user_id))
    ).first()
    if holding:
        return holding
    holding = Holding(stock_id=stock_id, user_id=user_id)
    session.add(holding)
    session.flush()
    return holding


def _update_holding_from_row(session: Session, holding: Holding, row: HoldingImportRow) -> None:
    changed_at = utc_now()
    session.add(
        HoldingHistory(
            user_id=holding.user_id,
            stock_id=holding.stock_id,
            holding_id=holding.id,
            quantity=holding.quantity,
            average_cost=holding.average_cost,
            broker=holding.broker,
            trade_strategy=holding.trade_strategy,
            position_note=holding.position_note,
            previous_updated_at=holding.updated_at,
            changed_at=changed_at,
        )
    )
    holding.quantity = row.quantity or 0
    holding.average_cost = row.average_cost or 0
    holding.broker = row.broker
    holding.updated_at = changed_at
    session.add(holding)


def _normalize_trade_type(value: Any) -> str | None:
    text = str(value or "").strip().lower()
    if text in {"buy", "b", "买", "买入", "证券买入"}:
        return "buy"
    if text in {"sell", "s", "卖", "卖出", "证券卖出"}:
        return "sell"
    return None


def _normalize_warnings(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _to_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, int | float):
        return float(value)
    text = str(value).replace(",", "").replace("¥", "").replace("%", "").strip()
    if text in {"", "--", "-"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _to_int(value: Any) -> int | None:
    number = _to_float(value)
    if number is None:
        return None
    return max(int(round(number)), 0)


def _to_date(value: Any) -> date | None:
    if isinstance(value, date):
        return value
    text = _clean_text(value)
    if not text:
        return None
    normalized = text.replace("/", "-").replace(".", "-")
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(normalized, fmt).date()
        except ValueError:
            continue
    return None


def _clamp_confidence(value: Any) -> float:
    number = _to_float(value)
    if number is None:
        return 0
    return min(max(number, 0), 1)
