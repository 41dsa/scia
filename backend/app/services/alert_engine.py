from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models import Alert, Inventory, Logistics, Material, PriceRecord, PurchaseOrder, Supplier
from app.services.constants import LEVEL_CODE
from app.services.rules import inventory_reason, order_delay_days, price_reason
from app.services.settings_store import add_log, load_rules, now


def next_numbered_code(db: Session, model, prefix: str) -> str:
    db.flush()
    number = 0
    codes = [code for (code,) in db.query(model.code).filter(model.code.like(prefix + "%")).all()]
    codes.extend(str(getattr(obj, "code", "")) for obj in db.new if isinstance(obj, model))
    for code in codes:
        if not str(code).startswith(prefix):
            continue
        tail = str(code).rsplit("-", 1)[-1]
        if tail.isdigit():
            number = max(number, int(tail))
    return f"{prefix}{number + 1:03d}"


def next_alert_code(db: Session, moment: datetime | None = None) -> str:
    moment = moment or now()
    return next_numbered_code(db, Alert, f"ALT-{moment.strftime('%Y%m%d')}-")


def impact_for(level: str, text: str) -> dict:
    code = LEVEL_CODE.get(level, "MEDIUM")
    return {"production": code, "delivery": code, "cost": "LOW", "text": text}


def suggestions_for(alert_type: str) -> list[str]:
    mapping = {
        "库存不足": ["联系供应商确认交付", "查询备用供应商", "调整生产计划"],
        "库存缺货": ["立即确认可供应来源", "评估紧急采购", "通知生产计划调整排程"],
        "采购延期": ["向供应商确认最新交期", "评估分批到货", "同步生产与仓储计划"],
        "供应商延期": ["核对未完成订单", "要求供应商给出恢复交期", "准备备用供应渠道"],
        "供应商风险": ["复核评分构成", "约谈供应商", "评估关键物料替代来源"],
        "物流停滞": ["联系承运商核实位置", "通知采购和仓库", "评估是否需要备用供应"],
        "价格异常": ["对比其他供应商报价", "核查近期市场价格", "评估采购策略"],
    }
    return mapping.get(alert_type, ["核对源数据", "指定负责人反馈", "必要时同步生产计划"])


def make_alert(
    db: Session,
    *,
    alert_type: str,
    risk_level: str,
    object_type: str,
    object_code: str,
    object_name: str,
    description: str,
    discovered_at: datetime,
    status: str = "待处理",
    rule_name: str,
    rule_detail: str,
    cause: str,
    related_po_code: str = "",
    related_supplier_code: str = "",
    related_logistics_code: str = "",
    snapshot: dict | None = None,
    code: str | None = None,
) -> Alert:
    alert = Alert(
        code=code or next_alert_code(db, discovered_at),
        risk_level=risk_level,
        alert_type=alert_type,
        object_type=object_type,
        object_code=object_code,
        object_name=object_name,
        description=description,
        discovered_at=discovered_at,
        ai_status="未分析",
        status=status,
        rule_name=rule_name,
        rule_detail=rule_detail,
        cause=cause,
        impact=impact_for(risk_level, cause),
        suggestions=suggestions_for(alert_type),
        related_po_code=related_po_code,
        related_supplier_code=related_supplier_code,
        related_logistics_code=related_logistics_code,
        snapshot=snapshot or {},
    )
    db.add(alert)
    return alert


def open_alert_exists(db: Session, object_code: str, alert_type: str) -> bool:
    for obj in db.new:
        if (
            isinstance(obj, Alert)
            and obj.object_code == object_code
            and obj.alert_type == alert_type
            and obj.status in ("待处理", "处理中")
        ):
            return True
    return (
        db.query(Alert)
        .filter(
            Alert.object_code == object_code,
            Alert.alert_type == alert_type,
            Alert.status.in_(["待处理", "处理中"]),
        )
        .first()
        is not None
    )


def detect_inventory_codes(db: Session, material_codes: list[str]) -> list[Alert]:
    rules = load_rules(db)
    created: list[Alert] = []
    moment = now()
    for code in material_codes:
        material = db.query(Material).filter(Material.code == code).one_or_none()
        if material is None:
            continue
        inv = db.query(Inventory).filter(Inventory.material_id == material.id).one_or_none()
        if inv is None or inv.risk_level not in ("高风险", "中风险"):
            continue
        alert_type = "库存缺货" if inv.current_qty <= 0 else "库存不足"
        if open_alert_exists(db, material.code, alert_type):
            continue
        supplier = db.get(Supplier, inv.supplier_id)
        days = round(inv.available_days, 2)
        description = (
            f"{material.code} {material.name} 当前库存 {inv.current_qty:g}，安全库存 {inv.safety_qty:g}，"
            f"日均消耗 {inv.daily_consumption:g}，可用约 {days:g} 天，供应商预计 {inv.lead_time_days} 天到货。"
        )
        cause = inventory_reason(inv, rules)
        order = (
            db.query(PurchaseOrder)
            .filter(PurchaseOrder.material_id == material.id, PurchaseOrder.status != "已完成")
            .order_by(PurchaseOrder.id.asc())
            .first()
        )
        waybill = db.query(Logistics).filter(Logistics.material_id == material.id).order_by(Logistics.id.asc()).first()
        alert = make_alert(
            db,
            alert_type=alert_type,
            risk_level=inv.risk_level,
            object_type="inventory",
            object_code=material.code,
            object_name=f"{material.code} {material.name}",
            description=description,
            discovered_at=moment,
            rule_name="库存可用天数规则",
            rule_detail=cause,
            cause=cause,
            related_po_code=order.code if order else "",
            related_supplier_code=supplier.code if supplier else "",
            related_logistics_code=waybill.code if waybill else "",
            snapshot={
                "current_qty": inv.current_qty,
                "safety_qty": inv.safety_qty,
                "daily_consumption": inv.daily_consumption,
                "available_days": days,
                "lead_time_days": inv.lead_time_days,
                "in_transit_qty": inv.in_transit_qty,
            },
        )
        created.append(alert)
        add_log(db, "规则引擎发现异常", alert.code, "成功", description, moment)
    db.flush()
    return created


def sync_open_alert_levels(db: Session) -> int:
    rules = load_rules(db)
    changed = 0
    alerts = db.query(Alert).filter(Alert.status.in_(["待处理", "处理中"])).all()
    for alert in alerts:
        level = None
        detail = alert.rule_detail
        if alert.object_type == "inventory":
            material = db.query(Material).filter(Material.code == alert.object_code).one_or_none()
            inv = db.query(Inventory).filter(Inventory.material_id == material.id).one_or_none() if material else None
            if inv:
                level = inv.risk_level
                detail = inventory_reason(inv, rules)
        elif alert.object_type == "price":
            material = db.query(Material).filter(Material.code == alert.object_code).one_or_none()
            price = db.query(PriceRecord).filter(PriceRecord.material_id == material.id).one_or_none() if material else None
            if price:
                level = price.risk_level
                detail = price_reason(price.current_price, price.previous_price, price.change_ratio, rules)
        elif alert.object_type == "logistics":
            item = db.query(Logistics).filter(Logistics.code == alert.object_code).one_or_none()
            if item:
                level = item.risk_level
                detail = f"物流已 {item.stale_hours:g} 小时没有更新，当前节点 {item.current_node}。"
        elif alert.object_type == "purchase_order":
            order = db.query(PurchaseOrder).filter(PurchaseOrder.code == alert.object_code).one_or_none()
            if order:
                level = order.risk_level
                detail = f"计划到货 {order.plan_arrival.isoformat()}，预计到货 {order.eta_arrival.isoformat()}，延期 {order_delay_days(order.plan_arrival, order.eta_arrival)} 天。"
        elif alert.object_type == "supplier":
            supplier = db.query(Supplier).filter(Supplier.code == alert.object_code).one_or_none()
            if supplier:
                level = supplier.risk_level
                detail = f"供应商风险评分 {supplier.risk_score:g}，准时率 {supplier.on_time_rate:g}%。"
        if level and level != "正常" and (alert.risk_level != level or alert.rule_detail != detail):
            alert.risk_level = level
            alert.rule_detail = detail
            alert.cause = detail
            changed += 1
    return changed


def ensure_inventory_alert(db: Session, material_code: str) -> Alert | None:
    material = db.query(Material).filter(Material.code == material_code).one_or_none()
    if material is None:
        return None
    existing = (
        db.query(Alert)
        .filter(Alert.object_code == material_code, Alert.alert_type.in_(["库存不足", "库存缺货"]))
        .order_by(Alert.id.desc())
        .first()
    )
    if existing:
        return existing
    created = detect_inventory_codes(db, [material_code])
    return created[0] if created else None


def default_due(moment: datetime, hours: int) -> datetime:
    return moment + timedelta(hours=hours)
