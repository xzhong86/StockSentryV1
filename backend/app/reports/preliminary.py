from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlmodel import Session, select

from app.models import Holding, HoldingHistory, Report, Stock, TradeRecord, WatchlistItem
from app.models.base import utc_now
from app.models.enums import ReportStatus, ReportType
from app.providers.manager import provider_manager

MARKET_TIMEZONE = ZoneInfo("Asia/Shanghai")


@dataclass
class ProviderDataset:
    source: str | None = None
    records: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, str]] = field(default_factory=list)


@dataclass
class PreliminaryReportContext:
    stock: Stock
    watchlist: WatchlistItem | None
    holding: Holding | None
    holding_history: list[HoldingHistory]
    trades: list[TradeRecord]
    daily: ProviderDataset
    weekly: ProviderDataset
    monthly: ProviderDataset
    financials: ProviderDataset
    valuation: ProviderDataset
    generated_at: datetime


def generate_preliminary_report(session: Session, stock_id: int, user_id: int) -> Report:
    context = collect_preliminary_report_context(session, stock_id, user_id)
    content = build_preliminary_report_markdown(context)
    report = Report(
        user_id=user_id,
        report_type=ReportType.STOCK_PRELIMINARY,
        title=f"{context.stock.name} 初步报告",
        summary=_build_summary(context),
        content_markdown=content,
        prompt_profile={
            "stage": "preliminary",
            "stock_id": stock_id,
            "ts_code": context.stock.ts_code,
            "sources": _context_sources(context),
            "errors": _context_errors(context),
        },
        status=ReportStatus.COMPLETED,
        generated_at=context.generated_at,
    )
    session.add(report)
    session.commit()
    session.refresh(report)
    return report


def collect_preliminary_report_context(session: Session, stock_id: int, user_id: int) -> PreliminaryReportContext:
    stock = session.get(Stock, stock_id)
    if not stock or stock.user_id != user_id:
        raise HTTPException(status_code=404, detail="Stock not found")

    watchlist = session.exec(
        select(WatchlistItem).where(
            (WatchlistItem.stock_id == stock.id)
            & (WatchlistItem.user_id == user_id)
        )
    ).first()
    holding = session.exec(
        select(Holding).where(
            (Holding.stock_id == stock.id)
            & (Holding.user_id == user_id)
        )
    ).first()
    holding_history = session.exec(
        select(HoldingHistory)
        .where(
            (HoldingHistory.stock_id == stock.id)
            & (HoldingHistory.user_id == user_id)
        )
        .order_by(HoldingHistory.updated_at.desc(), HoldingHistory.id.desc())
        .limit(5)
    ).all()
    trades = session.exec(
        select(TradeRecord)
        .where(
            (TradeRecord.stock_id == stock.id)
            & (TradeRecord.user_id == user_id)
        )
        .order_by(TradeRecord.trade_date.desc(), TradeRecord.id.desc())
        .limit(8)
    ).all()

    today = date.today()
    return PreliminaryReportContext(
        stock=stock,
        watchlist=watchlist,
        holding=holding,
        holding_history=list(holding_history),
        trades=list(trades),
        daily=_provider_dataset(
            "get_daily_quotes",
            stock.ts_code,
            start_date=today - timedelta(days=370),
            end_date=today,
        ),
        weekly=_provider_dataset(
            "get_weekly_quotes",
            stock.ts_code,
            start_date=today - timedelta(days=730),
            end_date=today,
        ),
        monthly=_provider_dataset(
            "get_monthly_quotes",
            stock.ts_code,
            start_date=today - timedelta(days=3650),
            end_date=today,
        ),
        financials=_provider_dataset(
            "get_stock_financials",
            stock.ts_code,
            start_date=date(today.year - 3, 1, 1),
            end_date=date(today.year, 12, 31),
        ),
        valuation=_provider_dataset(
            "get_stock_daily_basic",
            [stock.ts_code],
            start_date=today - timedelta(days=183),
            end_date=today,
        ),
        generated_at=utc_now(),
    )


def build_preliminary_report_markdown(context: PreliminaryReportContext) -> str:
    stock = context.stock
    daily_points = _normalize_kline_records(context.daily.records)
    weekly_points = _normalize_kline_records(context.weekly.records)
    monthly_points = _normalize_kline_records(context.monthly.records)
    latest_quote = daily_points[-1] if daily_points else {}
    valuation_points = _normalize_valuation_records(context.valuation.records)
    latest_valuation = valuation_points[-1] if valuation_points else {}
    financial_points = _normalize_financial_records(context.financials.records)

    sections = [
        f"# {stock.name} 初步报告",
        "\n".join(
            [
                f"- 股票代码：{stock.ts_code}",
                f"- 生成时间：{_format_datetime(context.generated_at)}",
                "- 报告阶段：初步报告",
            ]
        ),
        _section("基本信息", _basic_info_lines(context)),
        _section("关注与持仓", _profile_lines(context, latest_quote)),
        _section("行情快照", _quote_lines(daily_points, latest_quote)),
        _section("估值与基本面", _valuation_lines(stock, latest_valuation)),
        _section("财务趋势", _financial_lines(financial_points)),
        _section("价格与K线", _price_trend_lines(daily_points, weekly_points, monthly_points)),
        _section("价格分布", _price_distribution_lines(daily_points, context.holding)),
        _section("交易记录", _trade_lines(context.trades)),
        _section("数据来源与缺口", _data_quality_lines(context)),
    ]
    return "\n\n".join(sections).strip() + "\n"


def _provider_dataset(method_name: str, *args, **kwargs) -> ProviderDataset:
    try:
        result = provider_manager.call(method_name, *args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - report should preserve available local data
        return ProviderDataset(errors=[{"source": method_name, "error": str(exc)}])
    return ProviderDataset(
        source=result.get("source"),
        records=list(result.get("data") or []),
        errors=list(result.get("errors") or []),
    )


def _basic_info_lines(context: PreliminaryReportContext) -> list[str]:
    stock = context.stock
    industry = " / ".join(
        value for value in [stock.sw_l1_name, stock.sw_l2_name, stock.sw_l3_name] if value
    )
    return [
        f"- 名称：{stock.name}",
        f"- 市场：{stock.market.value}",
        f"- 行业：{stock.industry or '-'}",
        f"- 申万行业：{industry or '-'}",
        f"- 地区：{stock.area or '-'}",
        f"- 上市日期：{_format_date(stock.list_date)}",
        f"- 基本面更新时间：{_format_datetime(stock.fundamentals_updated_at)}",
    ]


def _profile_lines(context: PreliminaryReportContext, latest_quote: dict[str, Any]) -> list[str]:
    watchlist = context.watchlist
    holding = context.holding
    current_price = _to_float(latest_quote.get("close"))
    quantity = holding.quantity if holding else 0
    average_cost = holding.average_cost if holding else 0
    profit_loss = (
        (current_price - average_cost) * quantity
        if current_price is not None and quantity > 0 and average_cost > 0
        else None
    )
    lines = [
        f"- 关注等级：{watchlist.attention_level.value if watchlist else '-'}",
        f"- 关注类型：{watchlist.focus_type if watchlist and watchlist.focus_type else '-'}",
        f"- 价格锚点：{_format_number(watchlist.price_anchor if watchlist else None)}",
        f"- 关注原因：{watchlist.reason if watchlist and watchlist.reason else '-'}",
        f"- 当前持仓：{quantity}",
        f"- 平均成本：{_format_number(average_cost if quantity > 0 else None)}",
        f"- 浮动盈亏：{_format_money(profit_loss)}",
        f"- 持仓备注：{holding.position_note if holding and holding.position_note else '-'}",
    ]
    if context.holding_history:
        lines.append("- 最近持仓历史：" + "；".join(
            f"{_format_datetime(item.updated_at)} 数量 {item.quantity} 成本 {_format_number(item.average_cost)}"
            for item in context.holding_history
        ))
    return lines


def _quote_lines(daily_points: list[dict[str, Any]], latest_quote: dict[str, Any]) -> list[str]:
    highs = [_to_float(point.get("high")) for point in daily_points]
    lows = [_to_float(point.get("low")) for point in daily_points]
    highs = [value for value in highs if value is not None]
    lows = [value for value in lows if value is not None]
    return [
        f"- 最新交易日：{_format_date(_parse_date(latest_quote.get('trade_date')))}",
        f"- 收盘价：{_format_number(latest_quote.get('close'))}",
        f"- 涨跌幅：{_format_percent(latest_quote.get('pct_chg'))}",
        f"- 成交量：{_format_compact(latest_quote.get('volume'))}",
        f"- 成交额：{_format_compact(latest_quote.get('amount'))}",
        f"- 近一年最高/最低：{_format_number(max(highs) if highs else None)} / {_format_number(min(lows) if lows else None)}",
    ]


def _valuation_lines(stock: Stock, latest_valuation: dict[str, Any]) -> list[str]:
    return [
        f"- 市盈率TTM：{_format_number(latest_valuation.get('pe_ttm'))}",
        f"- 市净率：{_format_number(latest_valuation.get('pb'))}",
        f"- 市销率TTM：{_format_number(latest_valuation.get('ps_ttm'))}",
        f"- 股息率TTM：{_format_percent(latest_valuation.get('dv_ttm'))}",
        f"- 每股收益TTM：{_format_number(stock.eps_ttm)}",
        f"- 每股净资产：{_format_number(stock.book_value_per_share)}",
        f"- 营收TTM：{_format_money(stock.revenue_ttm)}",
        f"- 净利润TTM：{_format_money(stock.net_income_ttm)}",
    ]


def _financial_lines(financial_points: list[dict[str, Any]]) -> list[str]:
    if not financial_points:
        return ["- 暂无财务趋势数据。"]
    lines = ["| 报告期 | 营业收入 | 归母净利润 | 毛利率 | 净利率 | ROE |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for point in financial_points[-6:]:
        lines.append(
            " | ".join(
                [
                    f"| {_format_date(point.get('period'))}",
                    _format_money(point.get("revenue")),
                    _format_money(point.get("net_profit")),
                    _format_percent(point.get("gross_margin")),
                    _format_percent(point.get("net_margin")),
                    f"{_format_percent(point.get('roe'))} |",
                ]
            )
        )
    return lines


def _price_trend_lines(
    daily_points: list[dict[str, Any]],
    weekly_points: list[dict[str, Any]],
    monthly_points: list[dict[str, Any]],
) -> list[str]:
    recent_daily = daily_points[-120:]
    daily_lows = [_to_float(point.get("low")) for point in recent_daily]
    daily_highs = [_to_float(point.get("high")) for point in recent_daily]
    daily_lows = [value for value in daily_lows if value is not None]
    daily_highs = [value for value in daily_highs if value is not None]
    latest = daily_points[-1] if daily_points else {}
    return [
        f"- 六个月日线数量：{len(daily_points[-183:])}",
        f"- 两年周线数量：{len(weekly_points)}",
        f"- 十年月线数量：{len(monthly_points)}",
        f"- 近六个月价格区间：{_format_number(min(daily_lows) if daily_lows else None)} - {_format_number(max(daily_highs) if daily_highs else None)}",
        f"- 最新收盘价相对近六个月区间：{_range_position(_to_float(latest.get('close')), daily_lows, daily_highs)}",
    ]


def _price_distribution_lines(daily_points: list[dict[str, Any]], holding: Holding | None) -> list[str]:
    recent_points = daily_points[-120:]
    valid_points = [
        point
        for point in recent_points
        if _to_float(point.get("low")) is not None and _to_float(point.get("high")) is not None
    ]
    if not valid_points:
        return ["- 暂无可用于价格分布的日线数据。"]

    lows = [_to_float(point.get("low")) for point in valid_points]
    highs = [_to_float(point.get("high")) for point in valid_points]
    close = _to_float(valid_points[-1].get("close"))
    low = min(value for value in lows if value is not None)
    high = max(value for value in highs if value is not None)
    average_cost = holding.average_cost if holding and holding.quantity > 0 and holding.average_cost > 0 else None
    cost_position = _range_position(average_cost, [low], [high]) if average_cost is not None else "-"
    return [
        f"- 分布交易日数量：{len(valid_points)}",
        f"- 分布价格区间：{_format_number(low)} - {_format_number(high)}",
        f"- 最新收盘价位置：{_range_position(close, [low], [high])}",
        f"- 持仓成本位置：{cost_position}",
    ]


def _trade_lines(trades: list[TradeRecord]) -> list[str]:
    if not trades:
        return ["- 暂无交易记录。"]
    lines = ["| 日期 | 类型 | 价格 | 数量 | 金额 | 原因 |", "| --- | --- | ---: | ---: | ---: | --- |"]
    for trade in trades:
        lines.append(
            f"| {_format_date(trade.trade_date)} | {trade.trade_type.value} | {_format_number(trade.price)} | "
            f"{trade.quantity} | {_format_money(trade.amount)} | {trade.reason or '-'} |"
        )
    return lines


def _data_quality_lines(context: PreliminaryReportContext) -> list[str]:
    lines = [
        f"- 日线来源：{context.daily.source or 'unavailable'}，记录数 {len(context.daily.records)}",
        f"- 周线来源：{context.weekly.source or 'unavailable'}，记录数 {len(context.weekly.records)}",
        f"- 月线来源：{context.monthly.source or 'unavailable'}，记录数 {len(context.monthly.records)}",
        f"- 财务来源：{context.financials.source or 'unavailable'}，记录数 {len(context.financials.records)}",
        f"- 估值来源：{context.valuation.source or 'unavailable'}，记录数 {len(context.valuation.records)}",
    ]
    errors = _context_errors(context)
    if errors:
        lines.append("- 数据错误：" + "；".join(f"{item['source']}: {item['error']}" for item in errors))
    return lines


def _section(title: str, lines: list[str]) -> str:
    return f"## {title}\n" + "\n".join(lines)


def _build_summary(context: PreliminaryReportContext) -> str:
    stock = context.stock
    watchlist = context.watchlist
    attention = watchlist.attention_level.value if watchlist else "未设置"
    return f"{stock.name}({stock.ts_code}) 初步报告已生成，关注等级 {attention}。"


def _context_sources(context: PreliminaryReportContext) -> dict[str, str | None]:
    return {
        "daily": context.daily.source,
        "weekly": context.weekly.source,
        "monthly": context.monthly.source,
        "financials": context.financials.source,
        "valuation": context.valuation.source,
    }


def _context_errors(context: PreliminaryReportContext) -> list[dict[str, str]]:
    return [
        *context.daily.errors,
        *context.weekly.errors,
        *context.monthly.errors,
        *context.financials.errors,
        *context.valuation.errors,
    ]


def _normalize_kline_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    points: list[dict[str, Any]] = []
    for record in records:
        trade_date = _parse_date(record.get("trade_date") or record.get("日期"))
        if trade_date is None:
            continue
        points.append(
            {
                "trade_date": trade_date,
                "open": _first_float(record, "open", "开盘"),
                "high": _first_float(record, "high", "最高"),
                "low": _first_float(record, "low", "最低"),
                "close": _first_float(record, "close", "收盘"),
                "volume": _first_float(record, "volume", "vol", "成交量"),
                "amount": _first_float(record, "amount", "成交额"),
                "pct_chg": _first_float(record, "pct_chg", "涨跌幅"),
            }
        )
    return sorted(points, key=lambda item: item["trade_date"])


def _normalize_valuation_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    points: list[dict[str, Any]] = []
    for record in records:
        trade_date = _parse_date(record.get("trade_date"))
        if trade_date is None:
            continue
        points.append(
            {
                "trade_date": trade_date,
                "pe_ttm": _to_float(record.get("pe_ttm")),
                "pb": _to_float(record.get("pb")),
                "ps_ttm": _to_float(record.get("ps_ttm") or record.get("ps")),
                "dv_ttm": _to_float(record.get("dv_ttm") or record.get("dv_ratio")),
            }
        )
    return sorted(points, key=lambda item: item["trade_date"])


def _normalize_financial_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records_by_period: dict[date, dict[str, Any]] = {}
    for record in records:
        period = _parse_date(record.get("end_date") or record.get("period"))
        if period is None:
            continue
        records_by_period[period] = {**records_by_period.get(period, {}), **record}

    points: list[dict[str, Any]] = []
    for period in sorted(records_by_period):
        record = records_by_period[period]
        points.append(
            {
                "period": period,
                "revenue": _first_float(record, "total_revenue", "revenue"),
                "net_profit": _to_float(record.get("n_income_attr_p")),
                "gross_margin": _to_float(record.get("grossprofit_margin")),
                "net_margin": _to_float(record.get("netprofit_margin")),
                "roe": _to_float(record.get("roe")),
            }
        )
    return points


def _range_position(price: float | None, lows: list[float], highs: list[float]) -> str:
    if price is None or not lows or not highs:
        return "-"
    low = min(lows)
    high = max(highs)
    if high == low:
        return "区间不足"
    position = (price - low) / (high - low) * 100
    return f"{_format_number(position)}%"


def _format_date(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    parsed = _parse_date(value)
    return parsed.isoformat() if parsed else str(value)


def _format_datetime(value: datetime | None) -> str:
    if value is None:
        return "-"
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(MARKET_TIMEZONE).strftime("%Y-%m-%d %H:%M")


def _format_number(value: Any) -> str:
    numeric = _to_float(value)
    if numeric is None:
        return "-"
    return f"{numeric:,.2f}"


def _format_percent(value: Any) -> str:
    numeric = _to_float(value)
    if numeric is None:
        return "-"
    return f"{numeric:,.2f}%"


def _format_money(value: Any) -> str:
    numeric = _to_float(value)
    if numeric is None:
        return "-"
    if abs(numeric) >= 100_000_000:
        return f"{numeric / 100_000_000:,.2f} 亿"
    if abs(numeric) >= 10_000:
        return f"{numeric / 10_000:,.2f} 万"
    return f"{numeric:,.2f}"


def _format_compact(value: Any) -> str:
    return _format_money(value)


def _parse_date(value: Any) -> date | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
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
