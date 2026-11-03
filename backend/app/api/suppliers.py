from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import one_or_404, paging
from app.core.database import get_db
from app.models import PurchaseOrder, Supplier
from app.services.kpi import supplier_summary
from app.services.present import apply_sort, fmt_dt, page_payload

router = APIRouter(prefix="/api/suppliers", tags=["suppliers"])


def _item(row: Supplier) -> dict:
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "materials": row.materials_text,
        "order_count": row.order_count,
        "on_time_rate": row.on_time_rate,
        "delay_count": row.delay_count,
        "quality_issues": row.quality_issues,
        "risk_level": row.risk_level,
        "risk_score": row.risk_score,
        "last_cooperation_at": fmt_dt(row.last_cooperation_at),
        "score_detail": row.score_detail,
    }


@router.get("")
def supplier_list(params: dict = Depends(paging), risk_level: str = "", metric: str = "", db: Session = Depends(get_db)):
    query = db.query(Supplier)
    if metric == "high_risk":
        query = query.filter(Supplier.risk_level.in_(["高风险", "严重风险"]))
    elif metric == "delay":
        query = query.filter(Supplier.delay_count >= 1)
    elif metric:
        raise HTTPException(status_code=400, detail="不支持的供应商筛选")
    if risk_level:
        query = query.filter(Supplier.risk_level == risk_level)
    if params["keyword"]:
        word = f"%{params['keyword']}%"
        query = query.filter(or_(Supplier.code.like(word), Supplier.name.like(word), Supplier.materials_text.like(word)))
    query = apply_sort(query, Supplier, params["sort_by"], params["sort_order"], {"on_time_rate", "risk_score", "order_count", "delay_count", "code"}, "risk_score")
    total = query.order_by(None).count()
    rows = query.offset((params["page"] - 1) * params["page_size"]).limit(params["page_size"]).all()
    summary = supplier_summary(db)
    return page_payload([_item(row) for row in rows], total, params["page"], params["page_size"], summary)


@router.get("/{key}")
def supplier_detail(key: str, db: Session = Depends(get_db)):
    row = one_or_404(db, Supplier, key)
    orders = (
        db.query(PurchaseOrder)
        .filter(PurchaseOrder.supplier_id == row.id)
        .order_by(PurchaseOrder.created_at.desc())
        .limit(10)
        .all()
    )
    summary = supplier_summary(db)
    return {
        "supplier": {
            **_item(row),
            "category": row.category,
            "contact": row.contact,
            "phone": row.phone,
            "city": row.city,
            "address": row.address,
            "lead_time_days": row.lead_time_days,
            "fulfillment_rate": row.fulfillment_rate,
        },
        "orders": [
            {"id": item.id, "code": item.code, "status": item.status, "amount": item.amount, "plan_arrival": fmt_dt(item.plan_arrival), "eta_arrival": fmt_dt(item.eta_arrival), "risk_level": item.risk_level}
            for item in orders
        ],
        "score_model": summary["score_model"],
    }
