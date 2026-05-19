import sys
from datetime import datetime
from types import SimpleNamespace

from app.providers.finshare_provider import FinShareProvider


def test_finshare_realtime_quotes_normalize_snapshot(monkeypatch):
    requested_codes = []
    snapshot = SimpleNamespace(
        code="000001.SZ",
        timestamp=datetime(2026, 5, 15, 10, 30),
        last_price=12.34,
        prev_close=12.0,
        day_open=12.1,
        day_high=12.5,
        day_low=11.9,
        change=0.34,
        change_pct=2.83,
        volume=123456,
        amount=9876543,
    )

    def get_snapshot_data(ts_code):
        requested_codes.append(ts_code)
        return snapshot

    fake_finshare = SimpleNamespace(
        get_snapshot_data=get_snapshot_data,
    )
    monkeypatch.setitem(sys.modules, "finshare", fake_finshare)

    records = FinShareProvider().get_realtime_quotes(["000001.SZ"])

    assert requested_codes == ["000001.SZ"]
    assert records == [
        {
            "ts_code": "000001.SZ",
            "symbol": "000001",
            "code": "000001",
            "price": 12.34,
            "close": 12.34,
            "previous_close": 12.0,
            "open": 12.1,
            "high": 12.5,
            "low": 11.9,
            "change": 0.34,
            "change_percent": 2.83,
            "volume": 123456,
            "amount": 9876543,
            "trade_time": datetime(2026, 5, 15, 10, 30),
        }
    ]


def test_finshare_historical_quotes_normalize_records(monkeypatch):
    fake_finshare = SimpleNamespace(
        get_historical_data=lambda *args, **kwargs: [
            {
                "trade_date": "2026-05-15",
                "open_price": 10.0,
                "high_price": 10.5,
                "low_price": 9.9,
                "close_price": 10.2,
                "volume": 1000,
                "amount": 10200,
                "change_pct": 1.4,
            }
        ],
    )
    monkeypatch.setitem(sys.modules, "finshare", fake_finshare)

    records = FinShareProvider().get_daily_quotes("000001.SZ")

    assert records == [
        {
            "trade_date": "2026-05-15",
            "open": 10.0,
            "high": 10.5,
            "low": 9.9,
            "close": 10.2,
            "volume": 1000,
            "amount": 10200,
            "pct_chg": 1.4,
        }
    ]


def test_finshare_stock_basic_normalizes_stock_list(monkeypatch):
    fake_finshare = SimpleNamespace(
        get_stock_list=lambda: [
            {
                "code": "600519",
                "name": "贵州茅台",
                "market": "sh",
                "industry": "白酒",
            }
        ],
    )
    monkeypatch.setitem(sys.modules, "finshare", fake_finshare)

    records = FinShareProvider().get_stock_basic()

    assert records == [
        {
            "ts_code": "600519.SH",
            "symbol": "600519",
            "code": "600519",
            "name": "贵州茅台",
            "market": "sh",
            "industry": "白酒",
            "area": None,
            "list_date": None,
        }
    ]
