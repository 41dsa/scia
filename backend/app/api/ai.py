from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.alerts import _analysis
from app.api.deps import one_or_404, paging
from app.core.database import get_db
from app.models import Alert, AlertAnalysis
from app.schemas.dto import AIAnalyzeRequest
from app.services.dify_service import analyze_alert
from app.services.present import apply_sort, fmt_dt, page_payload

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.get("/analyses")
def analyses(params: dict = Depends(paging), risk_level: str = "", db: Session = Depends(get_db)):
    query = db.query(AlertAnalysis)
    if risk_level:
        query = query.filter(AlertAnalysis.risk_level == risk_level)
    if params["keyword"]:
        word = f"%{params['keyword']}%"
        query = query.join(Alert, AlertAnalysis.alert_id == Alert.id).filter(
            (AlertAnalysis.code.like(word)) | (Alert.code.like(word)) | (AlertAnalysis.summary.like(word))
        )
    query = apply_sort(query, AlertAnalysis, params["sort_by"], params["sort_order"], {"analyzed_at", "confidence"}, "analyzed_at")
    total = query.order_by(None).count()
    rows = query.offset((params["page"] - 1) * params["page_size"]).limit(params["page_size"]).all()
    items = []
    for row in rows:
        alert = row.alert
        items.append(
            {
                "id": row.id,
                "code": row.code,
                "alert_id": row.alert_id,
                "alert_code": alert.code if alert else "",
                "analysis_type": row.analysis_type,
                "risk_level": row.risk_level,
                "summary": row.summary,
                "confidence": row.confidence,
                "analyzed_at": fmt_dt(row.analyzed_at),
                "status": row.status,
                "provider": row.provider,
            }
        )
    done = db.query(AlertAnalysis).count()
    return page_payload(items, total, params["page"], params["page_size"], {"total": done})


@router.get("/analyses/{key}")
def analysis_detail(key: str, db: Session = Depends(get_db)):
    row = one_or_404(db, AlertAnalysis, key)
    payload = _analysis(row)
    alert = row.alert
    payload["alert"] = None if alert is None else {"id": alert.id, "code": alert.code, "object_name": alert.object_name, "description": alert.description, "snapshot": alert.snapshot}
    return payload


@router.post("/analyze")
def analyze(body: AIAnalyzeRequest, db: Session = Depends(get_db)):
    alert = one_or_404(db, Alert, str(body.alert_id))
    try:
        result = analyze_alert(db, alert)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return _analysis(result)
