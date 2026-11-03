from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import one_or_404
from app.core.database import get_db
from app.models import RiskReport
from app.schemas.dto import ReportGenerate
from app.services.report_service import generate_report, report_dict

router = APIRouter(prefix="/api/risk-reports", tags=["reports"])


@router.get("")
def reports(report_type: str = "", db: Session = Depends(get_db)):
    query = db.query(RiskReport)
    if report_type:
        query = query.filter(RiskReport.report_type == report_type)
    rows = query.order_by(RiskReport.generated_at.desc()).all()
    return {"items": [report_dict(row) for row in rows], "total": len(rows)}


@router.get("/{report_id}")
def detail(report_id: int, db: Session = Depends(get_db)):
    row = one_or_404(db, RiskReport, str(report_id), code_field="title")
    if str(report_id).isdigit():
        found = db.get(RiskReport, report_id)
        if found:
            row = found
    return report_dict(row)


@router.post("/generate")
def generate(body: ReportGenerate, db: Session = Depends(get_db)):
    try:
        row = generate_report(db, body.report_type)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.refresh(row)
    return report_dict(row)
