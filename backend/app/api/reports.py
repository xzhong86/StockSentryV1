from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.api.deps import get_current_user
from app.core.database import get_session
from app.models import Report, User
from app.reports.preliminary import generate_preliminary_report
from app.schemas.reports import PreliminaryReportCreate, ReportRead

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("", response_model=list[ReportRead])
def list_reports(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    return session.exec(
        select(Report)
        .where(Report.user_id == current_user.id)
        .order_by(Report.generated_at.desc(), Report.id.desc())
    ).all()


@router.post("/preliminary", response_model=ReportRead)
def create_preliminary_report(
    payload: PreliminaryReportCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    return generate_preliminary_report(session, payload.stock_id, current_user.id)


@router.get("/{report_id}", response_model=ReportRead)
def get_report(
    report_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    report = session.get(Report, report_id)
    if not report or report.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Report not found")
    return report


@router.delete("/{report_id}")
def delete_report(
    report_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    report = session.get(Report, report_id)
    if not report or report.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Report not found")
    session.delete(report)
    session.commit()
    return {"message": "Deleted"}
