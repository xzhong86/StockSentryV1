import os

import pytest

from app.providers.akshare_provider import AkShareProvider


def test_realtime_quotes_reuse_full_market_cache_across_symbols():
    provider = AkShareProvider()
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


def test_realtime_quotes_refresh_after_ttl_expires():
    provider = AkShareProvider()
    calls = 0

    def fake_fetch():
        nonlocal calls
        calls += 1
        return [{"代码": "000001", "最新价": float(calls)}]

    provider._fetch_realtime_spot_records = fake_fetch

    first = provider.get_realtime_quotes(["000001.SZ"])
    provider._realtime_spot_cache_expires_at = 0.0
    second = provider.get_realtime_quotes(["000001.SZ"])

    assert calls == 2
    assert first == [{"代码": "000001", "最新价": 1.0}]
    assert second == [{"代码": "000001", "最新价": 2.0}]


def test_realtime_quotes_reuse_recent_fetch_error():
    provider = AkShareProvider()
    calls = 0

    def fake_fetch():
        nonlocal calls
        calls += 1
        raise RuntimeError("network failed")

    provider._fetch_realtime_spot_records = fake_fetch

    for _ in range(2):
        try:
            provider.get_realtime_quotes(["000001.SZ"])
        except RuntimeError as exc:
            assert str(exc) == "network failed"
        else:
            raise AssertionError("expected cached realtime fetch failure")

    assert calls == 1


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
