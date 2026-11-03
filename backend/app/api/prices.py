from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import one_or_404, paging
from app.core.database import get_db
from app.models import Material, PriceRecord, PurchaseOrder, Supplier
from app.services.kpi import price_summary
from app.services.present import apply_sort, fmt_dt, page_payload
from app.services.rules import load_rules, price_reason

router = APIRouter(prefix="/api/price-monitor", tags=["prices"])


def _item(row: PriceRecord) -> dict:
    return {
        "id": row.id,
        "material_code": row.material.code,
        "material_name": row.material.name,
        "category": row.material.category,
        "unit": row.material.unit,
        "current_price": row.current_price,
        "previous_price": row.previous_price,
        "change_amount": row.change_amount,
        "change_ratio": row.change_ratio,
        "supplier_name": row.supplier.name,
        "supplier_code": row.supplier.code,
        "updated_at": fmt_dt(row.updated_at),
        "risk_level": row.risk_level,
        "monitored": row.monitored,
        "history": row.history,
    }


@router.get("")
def price_list(params: dict = Depends(paging), risk_level: str = "", monitored: bool = True, metric: str = "", db: Session = Depends(get_db)):
    rules = load_rules(db)
    query = db.query(PriceRecord).options(joinedload(PriceRecord.material), joinedload(PriceRecord.supplier))
    if monitored:
        query = query.filter(PriceRecord.monitored.is_(True))
    if metric == "up":
        query = query.filter(PriceRecord.change_ratio >= rules["price_mid_ratio"] / 100)
    elif metric == "down":
        query = query.filter(PriceRecord.change_ratio < -0.0001)
    elif metric == "abnormal":
        query = query.filter(PriceRecord.risk_level == "高风险")
    elif metric:
        raise HTTPException(status_code=400, detail="不支持的价格筛选")
    if risk_level:
        query = query.filter(PriceRecord.risk_level == risk_level)
    joined_material = False
    if params["keyword"]:
        word = f"%{params['keyword']}%"
        query = query.join(PriceRecord.material).join(PriceRecord.supplier).filter(or_(Material.code.like(word), Material.name.like(word), Supplier.name.like(word)))
        joined_material = True
    if params["sort_by"]:
        query = apply_sort(query, PriceRecord, params["sort_by"], params["sort_order"], {"current_price", "change_ratio", "updated_at", "risk_level"}, "change_ratio")
    else:
        if not joined_material:
            query = query.join(PriceRecord.material)
        pin = case((Material.code == "RM-205", 0), else_=1)
        risk_order = case((PriceRecord.risk_level == "高风险", 0), (PriceRecord.risk_level == "中风险", 1), (PriceRecord.risk_level == "低风险", 2), else_=3)
        query = query.order_by(pin, risk_order, PriceRecord.change_ratio.desc())
    total = query.order_by(None).count()
    rows = query.offset((params["page"] - 1) * params["page_size"]).limit(params["page_size"]).all()
    return page_payload([_item(row) for row in rows], total, params["page"], params["page_size"], price_summary(db))


@router.get("/{key}")
def price_detail(key: str, db: Session = Depends(get_db)):
    if str(key).isdigit():
        row = db.get(PriceRecord, int(key))
    else:
        row = db.query(PriceRecord).join(Material).filter(Material.code == key).one_or_none()
    if row is None:
        row = one_or_404(db, PriceRecord, key)
    rules = load_rules(db)
    orders = db.query(PurchaseOrder).filter(PurchaseOrder.material_id == row.material_id).order_by(PurchaseOrder.created_at.desc()).limit(6).all()
    history = []
    points = list(row.history or [])
    for index, price in enumerate(points):
        history.append({"label": f"第 {index + 1} 次", "price": price})
    suggestions = ["对比其他供应商报价", "核查近期市场价格", "评估采购批次和策略"]
    if row.change_ratio < 0:
        suggestions = ["确认降价是否为阶段性促销", "核对品质和交期是否变化", "评估是否适合加大采购批量"]
    return {
        "price": _item(row),
        "supplier": {"code": row.supplier.code, "name": row.supplier.name, "on_time_rate": row.supplier.on_time_rate, "risk_level": row.supplier.risk_level},
        "history": history,
        "orders": [{"id": item.id, "code": item.code, "qty": item.qty, "amount": item.amount, "status": item.status, "eta_arrival": fmt_dt(item.eta_arrival)} for item in orders],
        "risk": {"level": row.risk_level, "reason": price_reason(row.current_price, row.previous_price, row.change_ratio, rules)},
        "thresholds": {"mid": rules["price_mid_ratio"], "high": rules["price_high_ratio"]},
        "suggestions": suggestions,
    }
