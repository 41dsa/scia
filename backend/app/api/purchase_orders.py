from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import one_or_404, paging
from app.core.database import get_db
from app.models import Logistics, Material, PurchaseOrder, Supplier
from app.services.constants import OPEN_PO_STATUSES
from app.services.kpi import purchase_summary
from app.services.present import apply_sort, fmt_dt, page_payload
from app.services.rules import load_rules, order_delay_days, order_risk

router = APIRouter(prefix="/api/purchase-orders", tags=["purchase-orders"])
FLOW = ["待确认", "采购中", "生产中", "运输中", "部分到货", "已完成"]


def _item(order: PurchaseOrder) -> dict:
    delay = max(0, order_delay_days(order.plan_arrival, order.eta_arrival))
    return {
        "id": order.id,
        "code": order.code,
        "supplier_name": order.supplier.name,
        "supplier_code": order.supplier.code,
        "material_code": order.material.code,
        "material_name": order.material.name,
        "qty": order.qty,
        "delivered_qty": order.delivered_qty,
        "plan_arrival": fmt_dt(order.plan_arrival),
        "eta_arrival": fmt_dt(order.eta_arrival),
        "amount": order.amount,
        "status": order.status,
        "risk_level": order.risk_level,
        "delay_days": delay,
    }


def _progress(order: PurchaseOrder) -> list[dict]:
    current = "运输中" if order.status == "延期" else order.status
    index = FLOW.index(current) if current in FLOW else 0
    steps = []
    for step_index, name in enumerate(FLOW):
        if order.status == "已完成" or step_index < index:
            state = "done"
        elif step_index == index:
            state = "current"
        else:
            state = "wait"
        steps.append({"name": name, "state": state})
    if order.status == "延期":
        steps.append({"name": f"延期 {max(0, order_delay_days(order.plan_arrival, order.eta_arrival))} 天", "state": "current"})
    return steps


def _suggestion(order: PurchaseOrder) -> str:
    if order.risk_level == "高风险":
        return "订单延期已达到高风险阈值。建议确认供应商实际完工时间，并评估分批交付或备用供应。"
    if order.risk_level == "中风险":
        return "预计到货晚于计划。建议同步生产计划，并要求供应商更新交期。"
    if order.status == "部分到货":
        return "订单已部分到货。建议核对未交数量和在途物流。"
    return "订单进度处于正常监控范围，继续跟踪计划到货日期。"


@router.get("")
def order_list(params: dict = Depends(paging), status: str = "", risk_level: str = "", metric: str = "", db: Session = Depends(get_db)):
    query = db.query(PurchaseOrder).options(joinedload(PurchaseOrder.supplier), joinedload(PurchaseOrder.material))
    if metric == "pending_delivery":
        query = query.filter(PurchaseOrder.status.in_(OPEN_PO_STATUSES))
    elif metric == "delayed":
        query = query.filter(PurchaseOrder.status == "延期")
    elif metric:
        raise HTTPException(status_code=400, detail="不支持的订单筛选")
    if status:
        query = query.filter(PurchaseOrder.status == status)
    if risk_level:
        query = query.filter(PurchaseOrder.risk_level == risk_level)
    if params["keyword"]:
        word = f"%{params['keyword']}%"
        query = query.join(PurchaseOrder.supplier).join(PurchaseOrder.material).filter(
            or_(PurchaseOrder.code.like(word), Supplier.name.like(word), Material.code.like(word), Material.name.like(word))
        )
    query = apply_sort(query, PurchaseOrder, params["sort_by"], params["sort_order"], {"amount", "plan_arrival", "eta_arrival", "status", "created_at"}, "created_at")
    total = query.order_by(None).count()
    rows = query.offset((params["page"] - 1) * params["page_size"]).limit(params["page_size"]).all()
    return page_payload([_item(row) for row in rows], total, params["page"], params["page_size"], purchase_summary(db))


@router.get("/{key}")
def order_detail(key: str, db: Session = Depends(get_db)):
    order = one_or_404(db, PurchaseOrder, key)
    order.supplier
    order.material
    rules = load_rules(db)
    waybills = db.query(Logistics).filter(Logistics.purchase_order_id == order.id).all()
    history = []
    if order.delivered_qty:
        history.append({"time": fmt_dt(order.plan_arrival), "qty": order.delivered_qty, "note": "已记录到货数量"})
    if order.status == "延期":
        history.append({"time": fmt_dt(order.eta_arrival), "qty": max(order.qty - order.delivered_qty, 0), "note": "预计剩余到货"})
    delay = max(0, order_delay_days(order.plan_arrival, order.eta_arrival))
    reason = f"计划到货 {order.plan_arrival.isoformat()}，预计到货 {order.eta_arrival.isoformat()}。"
    if order.status == "延期":
        reason += f" 延期 {delay} 天，阈值 {rules['supplier_delay_days']:g} 天，当前判定 {order_risk(order.status, order.plan_arrival, order.eta_arrival, rules)}。"
    return {
        "order": _item(order),
        "supplier": {
            "code": order.supplier.code,
            "name": order.supplier.name,
            "on_time_rate": order.supplier.on_time_rate,
            "risk_level": order.supplier.risk_level,
            "contact": order.supplier.contact,
            "phone": order.supplier.phone,
            "city": order.supplier.city,
        },
        "material": {"code": order.material.code, "name": order.material.name, "category": order.material.category, "unit": order.material.unit},
        "logistics": [
            {"id": item.id, "code": item.code, "status": item.status, "current_node": item.current_node, "risk_level": item.risk_level, "last_updated_at": fmt_dt(item.last_updated_at)}
            for item in waybills
        ],
        "progress": _progress(order),
        "delivery_history": history,
        "risk_analysis": {"level": order.risk_level, "reason": reason},
        "ai_suggestion": _suggestion(order),
    }
