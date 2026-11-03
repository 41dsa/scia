from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Alert, Inventory, Logistics, PriceRecord, PurchaseOrder, RpaTask, Supplier, WorkOrder
from app.services.constants import OPEN_PO_STATUSES
from app.services.settings_store import get_setting, load_rules


def _round(value: float, digits: int = 1) -> float:
    return round(float(value or 0), digits)


def inventory_summary(db: Session) -> dict:
    rules = load_rules(db)
    total = db.query(func.count(Inventory.id)).scalar() or 0
    insufficient = (
        db.query(func.count(Inventory.id)).filter(Inventory.available_days < rules["inventory_mid_days"]).scalar() or 0
    )
    severe = db.query(func.count(Inventory.id)).filter(Inventory.available_days < rules["inventory_high_days"]).scalar() or 0
    healthy = db.query(func.count(Inventory.id)).filter(Inventory.current_qty >= Inventory.safety_qty).scalar() or 0
    soon = db.query(func.count(Inventory.id)).filter(Inventory.available_days < Inventory.lead_time_days).scalar() or 0
    return {
        "total": total,
        "insufficient": insufficient,
        "severe": severe,
        "health_rate": _round(healthy / total * 100) if total else 0,
        "stockout_soon": soon,
    }


def purchase_summary(db: Session) -> dict:
    total = db.query(func.count(PurchaseOrder.id)).scalar() or 0
    delayed = db.query(func.count(PurchaseOrder.id)).filter(PurchaseOrder.status == "延期").scalar() or 0
    pending = db.query(func.count(PurchaseOrder.id)).filter(PurchaseOrder.status.in_(OPEN_PO_STATUSES)).scalar() or 0
    amount = db.query(func.coalesce(func.sum(PurchaseOrder.amount), 0)).scalar() or 0
    return {
        "total": total,
        "pending_delivery": pending,
        "delayed": delayed,
        "delay_rate": _round(delayed / total * 100) if total else 0,
        "amount": int(amount),
    }


def supplier_summary(db: Session) -> dict:
    rules = load_rules(db)
    total = db.query(func.count(Supplier.id)).scalar() or 0
    high = db.query(func.count(Supplier.id)).filter(Supplier.risk_level.in_(["高风险", "严重风险"])).scalar() or 0
    avg_rate = db.query(func.avg(Supplier.on_time_rate)).scalar() or 0
    delay_suppliers = db.query(func.count(Supplier.id)).filter(Supplier.delay_count >= 1).scalar() or 0
    return {
        "total": total,
        "high_risk": high,
        "avg_on_time_rate": _round(avg_rate),
        "delay_suppliers": delay_suppliers,
        "score_model": {
            "weights": [
                {"key": "timeliness", "name": "交付及时性", "weight": rules.get("weight_timeliness", 40)},
                {"key": "delay", "name": "历史延期", "weight": rules.get("weight_delay", 25)},
                {"key": "quality", "name": "质量异常", "weight": rules.get("weight_quality", 20)},
                {"key": "fulfillment", "name": "订单履约", "weight": rules.get("weight_fulfillment", 15)},
            ],
            "bands": [
                {"level": "低风险", "range": f"0-{rules.get('supplier_mid_score', 30):g}"},
                {"level": "中风险", "range": f"{rules.get('supplier_mid_score', 30):g}-{rules.get('supplier_high_score', 60):g}"},
                {"level": "高风险", "range": f"{rules.get('supplier_high_score', 60):g}-{rules.get('supplier_severe_score', 80):g}"},
                {"level": "严重风险", "range": f"{rules.get('supplier_severe_score', 80):g}-100"},
            ],
            "explanation": "分数越高风险越高。交付及时性按准时率折算，历史延期、质量异常和订单履约按可解释规则计分，不是黑盒模型。",
        },
    }


def logistics_summary(db: Session) -> dict:
    rules = load_rules(db)
    total = db.query(func.count(Logistics.id)).scalar() or 0
    in_transit = db.query(func.count(Logistics.id)).filter(Logistics.status == "运输中").scalar() or 0
    exceptions = db.query(func.count(Logistics.id)).filter(Logistics.status == "异常").scalar() or 0
    stalled = db.query(func.count(Logistics.id)).filter(Logistics.stale_hours >= rules["logistics_stall_hours"]).scalar() or 0
    avg_duration = db.query(func.avg(Logistics.duration_days)).scalar() or 0
    return {
        "total": total,
        "in_transit": in_transit,
        "exceptions": exceptions,
        "stalled": stalled,
        "avg_duration_days": _round(avg_duration),
    }


def price_summary(db: Session) -> dict:
    rules = load_rules(db)
    rows = db.query(PriceRecord).filter(PriceRecord.monitored.is_(True)).all()
    mid = rules["price_mid_ratio"] / 100
    up = sum(1 for row in rows if row.change_ratio >= mid)
    down = sum(1 for row in rows if row.change_ratio < -0.0001)
    abnormal = sum(1 for row in rows if row.risk_level == "高风险")
    changed = [row.change_ratio for row in rows if abs(row.change_ratio) > 0.0001]
    avg_ratio = sum(changed) / len(changed) if changed else 0
    return {
        "monitored": len(rows),
        "up": up,
        "down": down,
        "abnormal": abnormal,
        "avg_change_ratio": round(avg_ratio, 4),
    }


def alert_summary(db: Session) -> dict:
    total = db.query(func.count(Alert.id)).scalar() or 0
    def level_count(level: str) -> int:
        return db.query(func.count(Alert.id)).filter(Alert.risk_level == level).scalar() or 0

    pending = db.query(func.count(Alert.id)).filter(Alert.status == "待处理").scalar() or 0
    return {
        "total": total,
        "high": level_count("高风险"),
        "medium": level_count("中风险"),
        "low": level_count("低风险"),
        "pending": pending,
    }


def work_order_summary(db: Session) -> dict:
    def status_count(status: str) -> int:
        return db.query(func.count(WorkOrder.id)).filter(WorkOrder.status == status).scalar() or 0

    done = db.query(WorkOrder.handling_minutes).filter(WorkOrder.status == "已完成", WorkOrder.handling_minutes.is_not(None)).all()
    minutes = [row[0] for row in done if row[0] is not None]
    avg_hours = round(sum(minutes) / len(minutes) / 60, 1) if minutes else 0
    return {
        "pending": status_count("待处理"),
        "processing": status_count("处理中"),
        "confirming": status_count("待确认"),
        "done": status_count("已完成"),
        "avg_hours": avg_hours,
        "total": db.query(func.count(WorkOrder.id)).scalar() or 0,
    }


def rpa_today_count(db: Session) -> int:
    data_date = get_setting(db, "data_date", "2026-11-02") or "2026-11-02"
    start = datetime.strptime(data_date, "%Y-%m-%d")
    end = start + timedelta(days=1)
    return db.query(func.count(RpaTask.id)).filter(RpaTask.created_at >= start, RpaTask.created_at < end).scalar() or 0


def dashboard_overview(db: Session) -> dict:
    purchase = purchase_summary(db)
    inventory = inventory_summary(db)
    logistics = logistics_summary(db)
    alerts = alert_summary(db)
    work_orders = work_order_summary(db)
    supplier_total = db.query(func.count(Supplier.id)).scalar() or 0
    material_total = inventory["total"]
    return {
        "supplier_count": supplier_total,
        "material_count": material_total,
        "purchase_order_count": purchase["total"],
        "inventory_risk_count": inventory["insufficient"],
        "logistics_exception_count": logistics["exceptions"],
        "high_risk_alerts": alerts["high"],
        "medium_risk_alerts": alerts["medium"],
        "low_risk_alerts": alerts["low"],
        "pending_work_orders": work_orders["pending"],
        "today_rpa_tasks": rpa_today_count(db),
        "trend": risk_trend(db),
        "risk_distribution": risk_distribution(db),
        "supplier_delivery": supplier_delivery(db),
    }


TYPE_GROUP = {
    "库存不足": "库存风险",
    "库存缺货": "库存风险",
    "采购延期": "采购风险",
    "供应商延期": "供应商风险",
    "供应商风险": "供应商风险",
    "物流停滞": "物流风险",
    "价格异常": "价格风险",
}


def risk_distribution(db: Session) -> list[dict]:
    buckets = {"库存风险": 0, "采购风险": 0, "供应商风险": 0, "物流风险": 0, "价格风险": 0}
    for alert_type, count in db.query(Alert.alert_type, func.count(Alert.id)).group_by(Alert.alert_type).all():
        group = TYPE_GROUP.get(alert_type, "采购风险")
        buckets[group] = buckets.get(group, 0) + count
    return [{"name": name, "value": value} for name, value in buckets.items()]


def risk_trend(db: Session) -> list[dict]:
    data_date = get_setting(db, "data_date", "2026-11-02") or "2026-11-02"
    end_day = datetime.strptime(data_date, "%Y-%m-%d").date()
    points = []
    for offset in range(6, -1, -1):
        day = end_day - timedelta(days=offset)
        start = datetime.combine(day, datetime.min.time())
        end = start + timedelta(days=1)
        rows = db.query(Alert.risk_level).filter(Alert.discovered_at >= start, Alert.discovered_at < end).all()
        high = sum(1 for (level,) in rows if level == "高风险")
        medium = sum(1 for (level,) in rows if level == "中风险")
        low = sum(1 for (level,) in rows if level == "低风险")
        points.append({"date": day.isoformat(), "total": len(rows), "high": high, "medium": medium, "low": low})
    return points


def supplier_delivery(db: Session) -> list[dict]:
    worst = db.query(Supplier).order_by(Supplier.on_time_rate.asc(), Supplier.id.asc()).limit(4).all()
    best = db.query(Supplier).order_by(Supplier.on_time_rate.desc(), Supplier.id.asc()).limit(4).all()
    merged = {item.id: item for item in worst + best}
    ordered = sorted(merged.values(), key=lambda item: item.on_time_rate)
    return [{"name": item.name, "on_time_rate": item.on_time_rate, "code": item.code} for item in ordered]
