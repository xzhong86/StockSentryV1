from datetime import datetime
from zoneinfo import ZoneInfo

from app.scheduler.jobs import build_scheduler, _should_scan_now


MARKET_TIMEZONE = ZoneInfo("Asia/Shanghai")


def test_monitor_engine_scan_first_fires_at_market_open():
    scheduler = build_scheduler()
    job = scheduler.get_job("monitor_engine_scan")

    next_fire = job.trigger.get_next_fire_time(
        None,
        datetime(2026, 5, 19, 9, 0, tzinfo=MARKET_TIMEZONE),
    )

    assert next_fire == datetime(2026, 5, 19, 9, 30, tzinfo=MARKET_TIMEZONE)


def test_monitor_engine_scan_repeats_every_30_minutes_during_market_hours():
    scheduler = build_scheduler()
    job = scheduler.get_job("monitor_engine_scan")
    previous_fire = datetime(2026, 5, 19, 9, 30, tzinfo=MARKET_TIMEZONE)

    next_fire = job.trigger.get_next_fire_time(
        previous_fire,
        previous_fire,
    )

    assert next_fire == datetime(2026, 5, 19, 10, 0, tzinfo=MARKET_TIMEZONE)


def test_monitor_engine_scan_skips_lunch_break():
    scheduler = build_scheduler()
    job = scheduler.get_job("monitor_engine_scan")
    previous_fire = datetime(2026, 5, 19, 11, 30, tzinfo=MARKET_TIMEZONE)

    next_fire = job.trigger.get_next_fire_time(
        previous_fire,
        previous_fire,
    )

    assert next_fire == datetime(2026, 5, 19, 13, 0, tzinfo=MARKET_TIMEZONE)


def test_should_scan_now_uses_market_trading_status(monkeypatch):
    class FakeProviderManager:
        def is_trading_time(self):
            return type("TradingStatus", (), {"is_trading_time": False})()

    monkeypatch.setattr("app.scheduler.jobs.provider_manager", FakeProviderManager())

    assert _should_scan_now() is False


def test_should_scan_now_skips_when_trading_status_is_unavailable(monkeypatch):
    class FakeProviderManager:
        def is_trading_time(self):
            raise RuntimeError("calendar unavailable")

    monkeypatch.setattr("app.scheduler.jobs.provider_manager", FakeProviderManager())

    assert _should_scan_now() is False
