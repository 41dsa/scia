from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import one_or_404, paging
from app.core.database import get_db
from app.models import Alert, AlertAnalysis, Inventory, Material, PurchaseOrder
from app.services.constants import DATA_CLOCK
from app.services.kpi import inventory_summary
from app.services.present import apply_sort, fmt_dt, page_payload
from app.services.rules import inventory_reason, load_rules

router = APIRouter(tags=["inventory"])


def _item(inv: Inventory) -> dict:
    return {
        "id": inv.id,
        "material_code": inv.material.code,
        "material_name": inv.material.name,
        "category": inv.material.category,
        "unit": inv.material.unit,
        "warehouse": inv.warehouse,
        "current_qty": inv.current_qty,
        "safety_qty": inv.safety_qty,
        "daily_consumption": inv.daily_consumption,
        "available_days": round(inv.available_days, 2),
        "in_transit_qty": inv.in_transit_qty,
        "eta_date": fmt_dt(inv.eta_date),
        "lead_time_days": inv.lead_time_days,
        "supplier_name": inv.supplier.name,
        "supplier_code": inv.supplier.code,
        "risk_level": inv.risk_level,
        "updated_at": fmt_dt(inv.updated_at),
    }


def _trend(inv: Inventory) -> list[dict]:
    usage = list(inv.consumption_30d or []) or [inv.daily_consumption] * 30
    level = inv.current_qty + sum(usage)
    start = DATA_CLOCK.date() - timedelta(days=len(usage) - 1)
    points = []
    for index, consumed in enumerate(usage):
        level -= consumed
        points.append({"date": (start + timedelta(days=index)).isoformat(), "consumption": consumed, "stock": round(max(level, 0), 2)})
    if points:
        points[-1]["stock"] = inv.current_qty
    return points


@router.get("/api/materials")
def materials(params: dict = Depends(paging), db: Session = Depends(get_db)):
    query = db.query(Material)
    if params["keyword"]:
        word = f"%{params['keyword']}%"
        query = query.filter(or_(Material.code.like(word), Material.name.like(word), Material.category.like(word)))
    query = apply_sort(query, Material, params["sort_by"], params["sort_order"], {"code", "name", "category"}, "code")
    total = query.order_by(None).count()
    rows = query.offset((params["page"] - 1) * params["page_size"]).limit(params["page_size"]).all()
    items = [{"id": row.id, "code": row.code, "name": row.name, "category": row.category, "unit": row.unit, "spec": row.spec} for row in rows]
    return page_payload(items, total, params["page"], params["page_size"], {"total": db.query(Material).count()})


@router.get("/api/inventory")
def inventory_list(
    params: dict = Depends(paging),
    risk_level: str = "",
    warehouse: str = "",
    metric: str = "",
    db: Session = Depends(get_db),
):
    rules = load_rules(db)
    query = db.query(Inventory).options(joinedload(Inventory.material), joinedload(Inventory.supplier))
    if metric == "insufficient":
        query = query.filter(Inventory.available_days < rules["inventory_mid_days"])
    elif metric == "severe":
        query = query.filter(Inventory.available_days < rules["inventory_high_days"])
    elif metric == "stockout_soon":
        query = query.filter(Inventory.available_days < Inventory.lead_time_days)
    elif metric:
        raise HTTPException(status_code=400, detail="不支持的库存筛选")
    if risk_level:
        query = query.filter(Inventory.risk_level == risk_level)
    if warehouse:
        query = query.filter(Inventory.warehouse == warehouse)
    if params["keyword"]:
        word = f"%{params['keyword']}%"
        query = query.join(Inventory.material).join(Inventory.supplier).filter(
            or_(Material.code.like(word), Material.name.like(word), Inventory.warehouse.like(word))
        )
    query = apply_sort(query, Inventory, params["sort_by"], params["sort_order"], {"available_days", "current_qty", "updated_at", "risk_level", "id"}, "available_days")
    if params["sort_by"] is None:
        query = query.order_by(None).order_by(Inventory.available_days.asc(), Inventory.id.asc())
    total = query.order_by(None).count()
    rows = query.offset((params["page"] - 1) * params["page_size"]).limit(params["page_size"]).all()
    return page_payload([_item(row) for row in rows], total, params["page"], params["page_size"], inventory_summary(db))


@router.get("/api/inventory/{key}")
def inventory_detail(key: str, db: Session = Depends(get_db)):
    inv = one_or_404(db, Inventory, key)
    inv.material
    inv.supplier
    rules = load_rules(db)
    orders = (
        db.query(PurchaseOrder)
        .options(joinedload(PurchaseOrder.supplier))
        .filter(PurchaseOrder.material_id == inv.material_id)
        .order_by(PurchaseOrder.created_at.desc())
        .limit(8)
        .all()
    )
    alert = (
        db.query(Alert)
        .filter(Alert.object_code == inv.material.code, Alert.alert_type.in_(["库存不足", "库存缺货"]))
        .order_by(Alert.id.desc())
        .first()
    )
    analysis = None
    if alert:
        analysis = db.query(AlertAnalysis).filter(AlertAnalysis.alert_id == alert.id).order_by(AlertAnalysis.id.desc()).first()
    gap = round(inv.lead_time_days - inv.available_days, 2)
    return {
        "inventory": _item(inv),
        "material": {"code": inv.material.code, "name": inv.material.name, "category": inv.material.category, "unit": inv.material.unit, "spec": inv.material.spec},
        "supplier": {
            "code": inv.supplier.code,
            "name": inv.supplier.name,
            "on_time_rate": inv.supplier.on_time_rate,
            "lead_time_days": inv.lead_time_days,
            "phone": inv.supplier.phone,
        },
        "trend": _trend(inv),
        "purchase_orders": [
            {"id": row.id, "code": row.code, "status": row.status, "qty": row.qty, "delivered_qty": row.delivered_qty, "plan_arrival": fmt_dt(row.plan_arrival), "eta_arrival": fmt_dt(row.eta_arrival), "risk_level": row.risk_level}
            for row in orders
        ],
        "risk": {
            "level": inv.risk_level,
            "reason": inventory_reason(inv, rules),
            "available_days": round(inv.available_days, 2),
            "lead_time_days": inv.lead_time_days,
            "gap_days": gap,
        },
        "alert": None if alert is None else {"id": alert.id, "code": alert.code, "status": alert.status, "risk_level": alert.risk_level, "ai_status": alert.ai_status},
        "analysis": None
        if analysis is None
        else {
            "id": analysis.id,
            "code": analysis.code,
            "risk_level": analysis.risk_level,
            "summary": analysis.summary,
            "root_causes": analysis.root_causes,
            "impact": analysis.impact,
            "recommendations": analysis.recommendations,
            "verification_questions": analysis.verification_questions,
            "confidence": analysis.confidence,
            "analyzed_at": fmt_dt(analysis.analyzed_at),
            "provider": analysis.provider,
        },
    }
