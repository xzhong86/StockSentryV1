from datetime import datetime

from sqlmodel import Field, SQLModel

from app.models.enums import ReportStatus, ReportType


class PreliminaryReportCreate(SQLModel):
    stock_id: int


class ReportRead(SQLModel):
    id: int
    user_id: int | None = None
    report_type: ReportType
    title: str
    summary: str | None = None
    content_markdown: str
    content_html: str | None = None
    ai_model: str | None = None
    prompt_profile: dict = Field(default_factory=dict)
    status: ReportStatus
    generated_at: datetime
    sent_email: bool
    sent_bark: bool
