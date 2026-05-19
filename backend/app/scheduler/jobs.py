from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlmodel import Session, select

from app.alerts.service import AlertMonitor
from app.core.database import engine
from app.models import User


def build_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")
    # Jobs are registered here, but the app does not start the scheduler yet.
    return scheduler


async def scan_alerts_for_active_users() -> None:
    with Session(engine) as session:
        users = session.exec(select(User).where(User.is_active == True)).all()  # noqa: E712
        for user in users:
            if user.id is not None:
                await AlertMonitor(session).scan_user(user.id, send_notifications=True)
