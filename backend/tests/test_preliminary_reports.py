from datetime import UTC, date, datetime

from sqlmodel import Session, SQLModel, create_engine

from app.models import Holding, Stock, TradeRecord, WatchlistItem
from app.models.enums import AttentionLevel, Market, ReportType, TradeType
from app.api.reports import delete_report
from app.reports import preliminary
from app.reports.preliminary import build_preliminary_report_markdown, generate_preliminary_report


def _session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'reports.sqlite3'}")
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def _seed_stock(session: Session) -> Stock:
    stock = Stock(
        user_id=1,
        ts_code="000001.SZ",
        symbol="000001",
        name="平安银行",
        market=Market.SZSE,
        industry="银行",
        area="深圳",
        shares_outstanding=1_000_000,
        eps_ttm=1.2,
        revenue_ttm=12_000_000_000,
        net_income_ttm=1_500_000_000,
        book_value_per_share=9.8,
    )
    session.add(stock)
    session.commit()
    session.refresh(stock)
    session.add(
        WatchlistItem(
            user_id=1,
            stock_id=stock.id,
            attention_level=AttentionLevel.HIGH,
            focus_type="长期观察",
            price_anchor=10,
            reason="银行基本面观察",
        )
    )
    session.add(Holding(user_id=1, stock_id=stock.id, quantity=1000, average_cost=9.5))
    session.add(
        TradeRecord(
            user_id=1,
            stock_id=stock.id,
            trade_type=TradeType.BUY,
            trade_date=date(2026, 5, 20),
            price=9.5,
            quantity=1000,
            amount=9500,
        )
    )
    session.commit()
    return stock


def _fake_provider_call(method_name, *args, **kwargs):
    del args, kwargs
    if method_name in {"get_daily_quotes", "get_weekly_quotes", "get_monthly_quotes"}:
        return {
            "source": "fake",
            "data": [
                {
                    "trade_date": "20260520",
                    "open": 9.8,
                    "high": 10.5,
                    "low": 9.6,
                    "close": 10.2,
                    "volume": 10000,
                    "amount": 102000,
                    "pct_chg": 1.2,
                }
            ],
            "errors": [],
        }
    if method_name == "get_stock_financials":
        return {
            "source": "fake",
            "data": [
                {
                    "end_date": "20260331",
                    "total_revenue": 100_000_000,
                    "n_income_attr_p": 20_000_000,
                    "grossprofit_margin": 40,
                    "netprofit_margin": 20,
                    "roe": 5,
                }
            ],
            "errors": [],
        }
    if method_name == "get_stock_daily_basic":
        return {
            "source": "fake",
            "data": [
                {
                    "trade_date": "20260520",
                    "pe_ttm": 8.5,
                    "pb": 1.1,
                    "ps_ttm": 2.0,
                    "dv_ttm": 3.2,
                }
            ],
            "errors": [],
        }
    raise AssertionError(f"unexpected provider method {method_name}")


def test_generate_preliminary_report_creates_markdown_report(tmp_path, monkeypatch):
    monkeypatch.setattr(preliminary.provider_manager, "call", _fake_provider_call)
    with _session(tmp_path) as session:
        stock = _seed_stock(session)

        report = generate_preliminary_report(session, stock.id, 1)

        assert report.id is not None
        assert report.user_id == 1
        assert report.report_type == ReportType.STOCK_PRELIMINARY
        assert report.title == "平安银行 初步报告"
        assert "## 基本信息" in report.content_markdown
        assert "## 行情快照" in report.content_markdown
        assert "## 财务趋势" in report.content_markdown
        assert "市盈率TTM" in report.content_markdown
        assert report.prompt_profile["stage"] == "preliminary"
        assert report.prompt_profile["ts_code"] == "000001.SZ"


def test_build_preliminary_report_markdown_keeps_provider_errors_visible(tmp_path, monkeypatch):
    def failing_provider_call(method_name, *args, **kwargs):
        del args, kwargs
        if method_name == "get_daily_quotes":
            raise RuntimeError("daily unavailable")
        return {"source": "fake", "data": [], "errors": []}

    monkeypatch.setattr(preliminary.provider_manager, "call", failing_provider_call)
    with _session(tmp_path) as session:
        stock = _seed_stock(session)
        context = preliminary.collect_preliminary_report_context(session, stock.id, 1)

        markdown = build_preliminary_report_markdown(context)

        assert "## 数据来源与缺口" in markdown
        assert "daily unavailable" in markdown


def test_preliminary_report_markdown_formats_generated_time_in_shanghai(tmp_path, monkeypatch):
    monkeypatch.setattr(preliminary.provider_manager, "call", _fake_provider_call)
    with _session(tmp_path) as session:
        stock = _seed_stock(session)
        context = preliminary.collect_preliminary_report_context(session, stock.id, 1)
        context.generated_at = datetime(2026, 6, 5, 2, 30, tzinfo=UTC)

        markdown = build_preliminary_report_markdown(context)

        assert "生成时间：2026-06-05 10:30" in markdown


def test_delete_report_requires_owner(tmp_path, monkeypatch):
    class CurrentUser:
        id = 2

    monkeypatch.setattr(preliminary.provider_manager, "call", _fake_provider_call)
    with _session(tmp_path) as session:
        stock = _seed_stock(session)
        report = generate_preliminary_report(session, stock.id, 1)

        try:
            delete_report(report.id, session, CurrentUser())
        except Exception as exc:  # noqa: BLE001 - assert FastAPI-style HTTP error below
            assert getattr(exc, "status_code", None) == 404
        else:
            raise AssertionError("other users should not delete the report")

        assert session.get(type(report), report.id) is not None


def test_delete_report_removes_owned_report(tmp_path, monkeypatch):
    class CurrentUser:
        id = 1

    monkeypatch.setattr(preliminary.provider_manager, "call", _fake_provider_call)
    with _session(tmp_path) as session:
        stock = _seed_stock(session)
        report = generate_preliminary_report(session, stock.id, 1)

        result = delete_report(report.id, session, CurrentUser())

        assert result == {"message": "Deleted"}
        assert session.get(type(report), report.id) is None
