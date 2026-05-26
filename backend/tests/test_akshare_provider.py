import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier, Lock
from zoneinfo import ZoneInfo

import pytest

from app.providers.akshare_provider import AkShareProvider


MARKET_TZ = ZoneInfo("Asia/Shanghai")


def test_realtime_quotes_reuse_full_market_file_cache_across_symbols(tmp_path):
    provider = AkShareProvider()
    provider._realtime_spot_cache_path = tmp_path / "akshare_realtime.json"
    provider._now = lambda: datetime(2026, 5, 19, 10, 0, tzinfo=MARKET_TZ)
    calls = 0

    def fake_fetch():
        nonlocal calls
        calls += 1
        return [
            {"代码": "000001", "最新价": 10.0},
            {"代码": "000002", "最新价": 20.0},
        ]

    provider._fetch_realtime_spot_records = fake_fetch

    first = provider.get_realtime_quotes(["000001.SZ"])
    second = provider.get_realtime_quotes(["000002.SZ"])

    assert calls == 1
    assert first == [{"代码": "000001", "最新价": 10.0}]
    assert second == [{"代码": "000002", "最新价": 20.0}]
    assert provider._realtime_spot_cache_path.exists()


def test_realtime_quotes_share_single_fetch_across_concurrent_cache_misses(tmp_path):
    provider = AkShareProvider()
    provider._realtime_spot_cache_path = tmp_path / "akshare_realtime.json"
    provider._now = lambda: datetime(2026, 5, 19, 10, 0, tzinfo=MARKET_TZ)
    start_barrier = Barrier(2)
    calls_lock = Lock()
    calls = 0

    def fake_fetch():
        nonlocal calls
        with calls_lock:
            calls += 1
        time.sleep(0.1)
        return [
            {"代码": "000001", "最新价": 10.0},
            {"代码": "000002", "最新价": 20.0},
        ]

    def get_quotes(ts_code: str):
        start_barrier.wait()
        return provider.get_realtime_quotes([ts_code])

    provider._fetch_realtime_spot_records = fake_fetch

    with ThreadPoolExecutor(max_workers=2) as executor:
        first_future = executor.submit(get_quotes, "000001.SZ")
        second_future = executor.submit(get_quotes, "000002.SZ")
        first = first_future.result(timeout=2)
        second = second_future.result(timeout=2)

    assert calls == 1
    assert first == [{"代码": "000001", "最新价": 10.0}]
    assert second == [{"代码": "000002", "最新价": 20.0}]


def test_realtime_quotes_match_sina_prefixed_symbols(tmp_path):
    provider = AkShareProvider()
    provider._realtime_spot_cache_path = tmp_path / "akshare_realtime.json"
    provider._now = lambda: datetime(2026, 5, 19, 10, 0, tzinfo=MARKET_TZ)
    provider._fetch_realtime_spot_records = lambda: [
        {"代码": "sz000001", "最新价": 10.0},
        {"代码": "sh600000", "最新价": 20.0},
    ]

    records = provider.get_realtime_quotes(["000001.SZ", "600000.SH"])

    assert records == [
        {"代码": "sz000001", "最新价": 10.0},
        {"代码": "sh600000", "最新价": 20.0},
    ]


def test_realtime_quotes_refresh_after_trading_ttl_expires(tmp_path):
    provider = AkShareProvider()
    provider._realtime_spot_cache_path = tmp_path / "akshare_realtime.json"
    current_time = datetime(2026, 5, 19, 10, 0, tzinfo=MARKET_TZ)
    provider._now = lambda: current_time
    calls = 0

    def fake_fetch():
        nonlocal calls
        calls += 1
        return [{"代码": "000001", "最新价": float(calls)}]

    provider._fetch_realtime_spot_records = fake_fetch

    first = provider.get_realtime_quotes(["000001.SZ"])
    current_time = datetime(2026, 5, 19, 10, 11, tzinfo=MARKET_TZ)
    second = provider.get_realtime_quotes(["000001.SZ"])

    assert calls == 2
    assert first == [{"代码": "000001", "最新价": 1.0}]
    assert second == [{"代码": "000001", "最新价": 2.0}]


def test_realtime_quotes_refresh_once_after_market_close(tmp_path):
    provider = AkShareProvider()
    provider._realtime_spot_cache_path = tmp_path / "akshare_realtime.json"
    current_time = datetime(2026, 5, 19, 14, 59, tzinfo=MARKET_TZ)
    provider._now = lambda: current_time
    calls = 0

    def fake_fetch():
        nonlocal calls
        calls += 1
        return [{"代码": "000001", "最新价": float(calls)}]

    provider._fetch_realtime_spot_records = fake_fetch

    first = provider.get_realtime_quotes(["000001.SZ"])
    current_time = datetime(2026, 5, 19, 15, 1, tzinfo=MARKET_TZ)
    second = provider.get_realtime_quotes(["000001.SZ"])
    current_time = datetime(2026, 5, 19, 15, 30, tzinfo=MARKET_TZ)
    third = provider.get_realtime_quotes(["000001.SZ"])

    assert calls == 2
    assert first == [{"代码": "000001", "最新价": 1.0}]
    assert second == [{"代码": "000001", "最新价": 2.0}]
    assert third == [{"代码": "000001", "最新价": 2.0}]


def test_realtime_quotes_refresh_at_market_open_after_premarket_cache(tmp_path):
    provider = AkShareProvider()
    provider._realtime_spot_cache_path = tmp_path / "akshare_realtime.json"
    current_time = datetime(2026, 5, 19, 9, 0, tzinfo=MARKET_TZ)
    provider._now = lambda: current_time
    calls = 0

    def fake_fetch():
        nonlocal calls
        calls += 1
        return [{"代码": "000001", "最新价": float(calls)}]

    provider._fetch_realtime_spot_records = fake_fetch

    first = provider.get_realtime_quotes(["000001.SZ"])
    current_time = datetime(2026, 5, 19, 9, 31, tzinfo=MARKET_TZ)
    second = provider.get_realtime_quotes(["000001.SZ"])

    assert calls == 2
    assert first == [{"代码": "000001", "最新价": 1.0}]
    assert second == [{"代码": "000001", "最新价": 2.0}]


def test_realtime_quotes_reuse_weekday_closed_cache_for_20_hours(tmp_path):
    provider = AkShareProvider()
    provider._realtime_spot_cache_path = tmp_path / "akshare_realtime.json"
    current_time = datetime(2026, 5, 19, 16, 0, tzinfo=MARKET_TZ)
    provider._now = lambda: current_time
    calls = 0

    def fake_fetch():
        nonlocal calls
        calls += 1
        return [{"代码": "000001", "最新价": float(calls)}]

    provider._fetch_realtime_spot_records = fake_fetch

    first = provider.get_realtime_quotes(["000001.SZ"])
    current_time = datetime(2026, 5, 20, 9, 0, tzinfo=MARKET_TZ)
    second = provider.get_realtime_quotes(["000001.SZ"])
    current_time = datetime(2026, 5, 20, 12, 1, tzinfo=MARKET_TZ)
    third = provider.get_realtime_quotes(["000001.SZ"])

    assert calls == 2
    assert first == [{"代码": "000001", "最新价": 1.0}]
    assert second == [{"代码": "000001", "最新价": 1.0}]
    assert third == [{"代码": "000001", "最新价": 2.0}]


def test_realtime_quotes_reuse_weekend_cache_for_48_hours(tmp_path):
    provider = AkShareProvider()
    provider._realtime_spot_cache_path = tmp_path / "akshare_realtime.json"
    current_time = datetime(2026, 5, 23, 10, 0, tzinfo=MARKET_TZ)
    provider._now = lambda: current_time
    calls = 0

    def fake_fetch():
        nonlocal calls
        calls += 1
        return [{"代码": "000001", "最新价": float(calls)}]

    provider._fetch_realtime_spot_records = fake_fetch

    first = provider.get_realtime_quotes(["000001.SZ"])
    current_time = datetime(2026, 5, 24, 9, 59, tzinfo=MARKET_TZ)
    second = provider.get_realtime_quotes(["000001.SZ"])
    current_time = datetime(2026, 5, 25, 10, 1, tzinfo=MARKET_TZ)
    third = provider.get_realtime_quotes(["000001.SZ"])

    assert calls == 2
    assert first == [{"代码": "000001", "最新价": 1.0}]
    assert second == [{"代码": "000001", "最新价": 1.0}]
    assert third == [{"代码": "000001", "最新价": 2.0}]


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_AKSHARE_TESTS") != "1",
    reason="Set RUN_LIVE_AKSHARE_TESTS=1 to call the live AkShare Xueqiu API.",
)
def test_stock_individual_spot_xq_returns_realtime_quote():
    import akshare as ak

    try:
        frame = ak.stock_individual_spot_xq(symbol="SH600000", timeout=10)
    except KeyError as exc:
        pytest.fail(f"Xueqiu realtime quote response did not contain expected field: {exc}")

    records = dict(zip(frame["item"], frame["value"], strict=False))

    assert not frame.empty
    assert records["代码"] == "SH600000"
    assert records["名称"]
    assert records["现价"] is not None
    assert records["昨收"] is not None
    assert records["今开"] is not None
    assert records["最高"] is not None
    assert records["最低"] is not None
    assert records["成交量"] is not None
    assert records["成交额"] is not None
    assert records["时间"]
