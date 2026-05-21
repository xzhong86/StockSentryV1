from sqlmodel import Session, select

from app.ai.service import AiAnalysisService
from app.models import AlertEvent, Holding, MonitorFocus, Report, Stock, WatchlistItem
from app.models.enums import ReportType


class ReportService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.ai = AiAnalysisService()

    async def generate_report(self, report_type: ReportType) -> Report:
        stocks = self.session.exec(select(Stock)).all()
        holdings = self.session.exec(select(Holding)).all()
        watch_items = self.session.exec(select(WatchlistItem)).all()
        focus_items = self.session.exec(select(MonitorFocus).order_by(MonitorFocus.score.desc()).limit(20)).all()
        recent_events = self.session.exec(select(AlertEvent).order_by(AlertEvent.event_time.desc()).limit(20)).all()

        context = "\n".join(
            [
                f"报告类型：{report_type.value}",
                f"关注股票数量：{len(watch_items)}",
                f"持仓数量：{len(holdings)}",
                f"重点监控数量：{len(focus_items)}",
                f"近期提醒数量：{len(recent_events)}",
                "股票列表：" + ", ".join([f"{s.name}({s.ts_code})" for s in stocks[:50]]),
            ]
        )
        content = await self.ai.summarize(context)
        report = Report(
            report_type=report_type,
            title=f"StockSentry {report_type.value} report",
            summary=content[:160],
            content_markdown=content,
            ai_model=self.ai.settings.openai_model,
        )
        self.session.add(report)
        self.session.commit()
        self.session.refresh(report)
        return report
