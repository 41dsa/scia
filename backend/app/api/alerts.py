from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import one_or_404, paging
from app.core.database import get_db
from app.models import Alert, AlertAnalysis, Logistics, OperationLog, PurchaseOrder, Supplier, WorkOrder
from app.services.dify_service import analyze_alert
from app.services.kpi import alert_summary
from app.services.present import apply_sort, fmt_dt, page_payload

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


def _item(row: Alert) -> dict:
    return {
        "id": row.id,
        "code": row.code,
        "risk_level": row.risk_level,
        "alert_type": row.alert_type,
        "object_type": row.object_type,
        "object_code": row.object_code,
        "object_name": row.object_name,
        "description": row.description,
        "discovered_at": fmt_dt(row.discovered_at),
        "ai_status": row.ai_status,
        "status": row.status,
    }


def _analysis(row: AlertAnalysis | None) -> dict | None:
    if row is None:
        return None
    return {
        "id": row.id,
        "code": row.code,
        "analysis_type": row.analysis_type,
        "risk_level": row.risk_level,
        "summary": row.summary,
        "root_causes": row.root_causes,
        "impact": row.impact,
        "recommendations": row.recommendations,
        "verification_questions": row.verification_questions,
        "confidence": row.confidence,
        "analyzed_at": fmt_dt(row.analyzed_at),
        "status": row.status,
        "provider": row.provider,
    }


@router.get("")
def alert_list(
    params: dict = Depends(paging),
    risk_level: str = "",
    alert_type: str = "",
    status: str = "",
    start_date: str = "",
    end_date: str = "",
    db: Session = Depends(get_db),
):
    query = db.query(Alert)
    if risk_level:
        query = query.filter(Alert.risk_level == risk_level)
    if alert_type:
        query = query.filter(Alert.alert_type == alert_type)
    if status:
        query = query.filter(Alert.status == status)
    if start_date:
        query = query.filter(Alert.discovered_at >= datetime.strptime(start_date, "%Y-%m-%d"))
    if end_date:
        query = query.filter(Alert.discovered_at < datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1))
    if params["keyword"]:
        word = f"%{params['keyword']}%"
        query = query.filter(or_(Alert.code.like(word), Alert.object_code.like(word), Alert.object_name.like(word), Alert.description.like(word)))
    query = apply_sort(query, Alert, params["sort_by"], params["sort_order"], {"discovered_at", "risk_level", "status", "alert_type"}, "discovered_at")
    total = query.order_by(None).count()
    rows = query.offset((params["page"] - 1) * params["page_size"]).limit(params["page_size"]).all()
    return page_payload([_item(row) for row in rows], total, params["page"], params["page_size"], alert_summary(db))


@router.get("/{key}")
def alert_detail(key: str, db: Session = Depends(get_db)):
    row = one_or_404(db, Alert, key)
    analysis = db.query(AlertAnalysis).filter(AlertAnalysis.alert_id == row.id).order_by(AlertAnalysis.id.desc()).first()
    orders = db.query(WorkOrder).filter(WorkOrder.alert_id == row.id).order_by(WorkOrder.created_at.desc()).all()
    purchase = db.query(PurchaseOrder).filter(PurchaseOrder.code == row.related_po_code).one_or_none() if row.related_po_code else None
    supplier = db.query(Supplier).filter(Supplier.code == row.related_supplier_code).one_or_none() if row.related_supplier_code else None
    waybill = db.query(Logistics).filter(Logistics.code == row.related_logistics_code).one_or_none() if row.related_logistics_code else None
    logs = (
        db.query(OperationLog)
        .filter(OperationLog.object_code.in_([row.code, row.object_code]))
        .order_by(OperationLog.created_at.desc())
        .limit(20)
        .all()
    )
    return {
        "alert": {**_item(row), "rule_name": row.rule_name, "rule_detail": row.rule_detail, "cause": row.cause, "impact": row.impact, "suggestions": row.suggestions, "snapshot": row.snapshot},
        "analysis": _analysis(analysis),
        "purchase_order": None if purchase is None else {"id": purchase.id, "code": purchase.code, "status": purchase.status, "risk_level": purchase.risk_level, "plan_arrival": fmt_dt(purchase.plan_arrival), "eta_arrival": fmt_dt(purchase.eta_arrival)},
        "supplier": None if supplier is None else {"id": supplier.id, "code": supplier.code, "name": supplier.name, "risk_level": supplier.risk_level, "risk_score": supplier.risk_score, "on_time_rate": supplier.on_time_rate},
        "logistics": None if waybill is None else {"id": waybill.id, "code": waybill.code, "status": waybill.status, "risk_level": waybill.risk_level, "current_node": waybill.current_node, "stale_hours": waybill.stale_hours},
        "work_orders": [{"id": item.id, "code": item.code, "status": item.status, "owner": item.owner, "progress": item.progress, "due_at": fmt_dt(item.due_at)} for item in orders],
        "operation_logs": [{"id": item.id, "username": item.username, "action": item.action, "result": item.result, "detail": item.detail, "created_at": fmt_dt(item.created_at)} for item in logs],
    }


@router.post("/{key}/analyze")
def analyze(key: str, db: Session = Depends(get_db)):
    row = one_or_404(db, Alert, key)
    try:
        result = analyze_alert(db, row)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return _analysis(result)
