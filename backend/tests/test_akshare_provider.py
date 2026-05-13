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
