from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.combining import OrTrigger
from apscheduler.triggers.cron import CronTrigger
from sqlmodel import Session, select

from app.core.database import engine
from app.models import User
from app.monitor.service import MonitorService
from app.providers.manager import provider_manager


def build_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")
    scheduler.add_job(
        scan_alerts_for_active_users,
        _monitor_scan_trigger(),
        id="monitor_engine_scan",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    return scheduler


def _monitor_scan_trigger() -> OrTrigger:
    return OrTrigger(
        [
            CronTrigger(day_of_week="mon-fri", hour=9, minute=30, timezone="Asia/Shanghai"),
            CronTrigger(day_of_week="mon-fri", hour="10-11", minute="0,30", timezone="Asia/Shanghai"),
            CronTrigger(day_of_week="mon-fri", hour="13-14", minute="0,30", timezone="Asia/Shanghai"),
            CronTrigger(day_of_week="mon-fri", hour=15, minute=0, timezone="Asia/Shanghai"),
        ]
    )


async def scan_alerts_for_active_users() -> None:
    if not _should_scan_now():
        return

    with Session(engine) as session:
        users = session.exec(select(User).where(User.is_active == True)).all()  # noqa: E712
        for user in users:
            if user.id is not None:
                await MonitorService(session).scan_user(user.id, send_notifications=True)


def _should_scan_now() -> bool:
    try:
        status = provider_manager.is_trading_time()
    except Exception:  # noqa: BLE001 - calendar/provider failure means trading day is unknown
        return False
    return status.is_trading_time
