from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import one_or_404, paging
from app.core.database import get_db
from app.models import Logistics, Material, PurchaseOrder, Supplier
from app.services.kpi import logistics_summary
from app.services.present import apply_sort, fmt_dt, page_payload
from app.services.rules import load_rules

router = APIRouter(prefix="/api/logistics", tags=["logistics"])


def _item(row: Logistics) -> dict:
    return {
        "id": row.id,
        "code": row.code,
        "purchase_order_code": row.purchase_order.code,
        "supplier_name": row.supplier.name,
        "material_code": row.material.code,
        "material_name": row.material.name,
        "carrier": row.carrier,
        "shipped_at": fmt_dt(row.shipped_at),
        "eta": fmt_dt(row.eta),
        "current_node": row.current_node,
        "last_updated_at": fmt_dt(row.last_updated_at),
        "status": row.status,
        "risk_level": row.risk_level,
        "stale_hours": row.stale_hours,
        "duration_days": row.duration_days,
    }


@router.get("")
def logistics_list(params: dict = Depends(paging), status: str = "", risk_level: str = "", stalled: bool = False, metric: str = "", db: Session = Depends(get_db)):
    query = db.query(Logistics).options(joinedload(Logistics.purchase_order), joinedload(Logistics.supplier), joinedload(Logistics.material))
    if metric == "exceptions":
        query = query.filter(Logistics.status == "异常")
    elif metric == "stalled":
        stalled = True
    elif metric:
        raise HTTPException(status_code=400, detail="不支持的物流筛选")
    if status:
        query = query.filter(Logistics.status == status)
    if risk_level:
        query = query.filter(Logistics.risk_level == risk_level)
    if stalled:
        rules = load_rules(db)
        query = query.filter(Logistics.stale_hours >= rules["logistics_stall_hours"])
    if params["keyword"]:
        word = f"%{params['keyword']}%"
        query = query.join(Logistics.purchase_order).join(Logistics.supplier).join(Logistics.material).filter(
            or_(Logistics.code.like(word), PurchaseOrder.code.like(word), Supplier.name.like(word), Material.code.like(word), Material.name.like(word))
        )
    query = apply_sort(query, Logistics, params["sort_by"], params["sort_order"], {"last_updated_at", "stale_hours", "duration_days", "status"}, "stale_hours")
    total = query.order_by(None).count()
    rows = query.offset((params["page"] - 1) * params["page_size"]).limit(params["page_size"]).all()
    return page_payload([_item(row) for row in rows], total, params["page"], params["page_size"], logistics_summary(db))


@router.get("/{key}")
def logistics_detail(key: str, db: Session = Depends(get_db)):
    row = one_or_404(db, Logistics, key)
    rules = load_rules(db)
    stalled = row.stale_hours >= rules["logistics_stall_hours"]
    nodes = []
    if row.shipped_at:
        nodes.append({"time": fmt_dt(row.shipped_at), "node": "已发货", "done": True})
    nodes.append({"time": fmt_dt(row.last_updated_at), "node": row.current_node, "done": True})
    nodes.append({"time": fmt_dt(row.eta), "node": "预计送达", "done": row.status == "已到货"})
    reason = f"距离上次更新 {row.stale_hours:g} 小时。"
    if stalled:
        reason += f" 已超过停滞阈值 {rules['logistics_stall_hours']:g} 小时。"
    elif row.status == "异常":
        reason += " 运单状态为异常，但尚未达到停滞时长。"
    else:
        reason += " 最近一次物流更新未超过停滞阈值。"
    return {
        "logistics": _item(row),
        "supplier": {"code": row.supplier.code, "name": row.supplier.name, "phone": row.supplier.phone},
        "material": {"code": row.material.code, "name": row.material.name},
        "purchase_order": {"id": row.purchase_order.id, "code": row.purchase_order.code, "status": row.purchase_order.status, "risk_level": row.purchase_order.risk_level},
        "nodes": nodes,
        "risk": {"level": row.risk_level, "reason": reason, "stalled": stalled},
    }
