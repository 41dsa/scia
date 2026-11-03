from datetime import datetime

from sqlalchemy.orm import Session

from app.models import Inventory, Logistics, PriceRecord, PurchaseOrder, Supplier
from app.services.constants import DATA_CLOCK
from app.services.settings_store import load_rules


def reference_now() -> datetime:
    return DATA_CLOCK


def available_days(current_qty: float, daily_consumption: float) -> float:
    if daily_consumption <= 0:
        return 9999.0
    return round(current_qty / daily_consumption, 4)


def inventory_risk(current_qty: float, safety_qty: float, days: float, lead_time_days: int, rules: dict[str, float]) -> str:
    if current_qty <= 0:
        return "高风险"
    if days < rules["inventory_high_days"]:
        return "高风险"
    gap = lead_time_days - days
    if days < rules["inventory_mid_days"] and gap >= rules["inventory_gap_days"]:
        return "高风险"
    if days < rules["inventory_mid_days"]:
        return "中风险"
    if current_qty < safety_qty:
        return "低风险"
    return "正常"


def inventory_reason(inv: Inventory, rules: dict[str, float]) -> str:
    days = round(inv.available_days, 2)
    if inv.current_qty <= 0:
        return "当前库存为 0，已经缺货。"
    if days < rules["inventory_high_days"]:
        return f"可用天数 {days:g} 天，低于高风险阈值 {rules['inventory_high_days']:g} 天。"
    gap = inv.lead_time_days - days
    if days < rules["inventory_mid_days"] and gap >= rules["inventory_gap_days"]:
        return (
            f"库存可用 {days:g} 天，供应商预计 {inv.lead_time_days} 天到货，"
            f"存在约 {gap:g} 天供应缺口。"
        )
    if days < rules["inventory_mid_days"]:
        return f"可用天数 {days:g} 天，低于中风险阈值 {rules['inventory_mid_days']:g} 天。"
    if inv.current_qty < inv.safety_qty:
        return f"当前库存 {inv.current_qty:g} 低于安全库存 {inv.safety_qty:g}。"
    return "库存高于安全库存，可用天数充足。"


def price_ratio(current_price: float, previous_price: float) -> float:
    if previous_price == 0:
        return 0.0
    return round((current_price - previous_price) / previous_price, 6)


def price_risk(ratio: float, rules: dict[str, float]) -> str:
    if ratio >= rules["price_high_ratio"] / 100:
        return "高风险"
    if ratio >= rules["price_mid_ratio"] / 100:
        return "中风险"
    return "正常"


def price_reason(current_price: float, previous_price: float, ratio: float, rules: dict[str, float]) -> str:
    percent = round(ratio * 100, 2)
    if ratio >= rules["price_high_ratio"] / 100:
        return f"采购价格由 {previous_price:g} 上涨到 {current_price:g}，涨幅 {percent:g}%，达到高风险阈值 {rules['price_high_ratio']:g}%。"
    if ratio >= rules["price_mid_ratio"] / 100:
        return f"采购价格由 {previous_price:g} 上涨到 {current_price:g}，涨幅 {percent:g}%，达到中风险阈值 {rules['price_mid_ratio']:g}%。"
    if ratio < 0:
        return f"采购价格由 {previous_price:g} 下降到 {current_price:g}，降幅 {abs(percent):g}%。下降只记录，不默认记为高风险。"
    return "价格波动未达到提醒阈值。"


def logistics_risk(status: str, stale_hours: float, rules: dict[str, float]) -> str:
    if stale_hours >= rules["logistics_high_hours"]:
        return "高风险"
    if stale_hours >= rules["logistics_stall_hours"]:
        return "中风险"
    if status == "异常":
        return "低风险"
    return "正常"


def order_delay_days(plan_arrival, eta_arrival) -> int:
    return (eta_arrival - plan_arrival).days


def order_risk(status: str, plan_arrival, eta_arrival, rules: dict[str, float]) -> str:
    if status == "延期":
        days = order_delay_days(plan_arrival, eta_arrival)
        if days >= rules["supplier_delay_days"]:
            return "高风险"
        if days >= 2:
            return "中风险"
        if days >= 1:
            return "低风险"
        return "低风险"
    if status == "部分到货":
        return "低风险"
    return "正常"


def supplier_components(on_time_rate: float, delay_count: int, quality_issues: int, fulfillment_rate: float) -> dict[str, float]:
    return {
        "timeliness": round(max(0.0, 100 - on_time_rate), 2),
        "delay": round(min(100.0, delay_count * 15), 2),
        "quality": round(min(100.0, quality_issues * 25), 2),
        "fulfillment": round(max(0.0, 100 - fulfillment_rate), 2),
    }


def supplier_score_detail(on_time_rate: float, delay_count: int, quality_issues: int, fulfillment_rate: float, rules: dict[str, float]) -> dict:
    parts = supplier_components(on_time_rate, delay_count, quality_issues, fulfillment_rate)
    weights = {
        "timeliness": rules["weight_timeliness"] / 100,
        "delay": rules["weight_delay"] / 100,
        "quality": rules["weight_quality"] / 100,
        "fulfillment": rules["weight_fulfillment"] / 100,
    }
    names = {
        "timeliness": "交付及时性",
        "delay": "历史延期",
        "quality": "质量异常",
        "fulfillment": "订单履约",
    }
    detail = {}
    total = 0.0
    for key, score in parts.items():
        contribution = round(score * weights[key], 2)
        total += contribution
        detail[key] = {
            "name": names[key],
            "score": score,
            "weight": weights[key],
            "contribution": contribution,
        }
    total = round(total, 1)
    detail["total"] = total
    detail["level"] = supplier_level(total, rules)
    detail["bands"] = [
        {"label": "低风险", "range": f"0-{rules['supplier_mid_score']:g}"},
        {"label": "中风险", "range": f"{rules['supplier_mid_score']:g}-{rules['supplier_high_score']:g}"},
        {"label": "高风险", "range": f"{rules['supplier_high_score']:g}-{rules['supplier_severe_score']:g}"},
        {"label": "严重风险", "range": f"{rules['supplier_severe_score']:g}-100"},
    ]
    return detail


def supplier_level(score: float, rules: dict[str, float]) -> str:
    if score >= rules["supplier_severe_score"]:
        return "严重风险"
    if score >= rules["supplier_high_score"]:
        return "高风险"
    if score >= rules["supplier_mid_score"]:
        return "中风险"
    return "低风险"


def apply_rules(db: Session) -> dict[str, float]:
    rules = load_rules(db)
    required = [
        "inventory_high_days",
        "inventory_mid_days",
        "inventory_gap_days",
        "logistics_stall_hours",
        "logistics_high_hours",
        "price_mid_ratio",
        "price_high_ratio",
        "supplier_delay_days",
        "supplier_mid_score",
        "supplier_high_score",
        "supplier_severe_score",
        "weight_timeliness",
        "weight_delay",
        "weight_quality",
        "weight_fulfillment",
    ]
    missing = [key for key in required if key not in rules]
    if missing:
        raise RuntimeError("风险规则缺失：" + "、".join(missing))

    for inv in db.query(Inventory).all():
        inv.available_days = available_days(inv.current_qty, inv.daily_consumption)
        inv.risk_level = inventory_risk(inv.current_qty, inv.safety_qty, inv.available_days, inv.lead_time_days, rules)

    for price in db.query(PriceRecord).all():
        price.change_amount = round(price.current_price - price.previous_price, 2)
        price.change_ratio = price_ratio(price.current_price, price.previous_price)
        price.risk_level = price_risk(price.change_ratio, rules)

    clock = reference_now()
    for item in db.query(Logistics).all():
        item.stale_hours = round((clock - item.last_updated_at).total_seconds() / 3600, 2)
        item.risk_level = logistics_risk(item.status, item.stale_hours, rules)

    for order in db.query(PurchaseOrder).all():
        order.risk_level = order_risk(order.status, order.plan_arrival, order.eta_arrival, rules)

    for supplier in db.query(Supplier).all():
        detail = supplier_score_detail(
            supplier.on_time_rate,
            supplier.delay_count,
            supplier.quality_issues,
            supplier.fulfillment_rate,
            rules,
        )
        supplier.score_detail = detail
        supplier.risk_score = detail["total"]
        supplier.risk_level = detail["level"]
    return rules


def validate_rule_values(values: dict[str, float]) -> None:
    if values.get("inventory_high_days", 0) >= values.get("inventory_mid_days", 1):
        raise ValueError("库存高风险阈值必须小于中风险阈值")
    if values.get("price_mid_ratio", 0) >= values.get("price_high_ratio", 1):
        raise ValueError("价格中风险阈值必须小于高风险阈值")
    if values.get("logistics_stall_hours", 0) >= values.get("logistics_high_hours", 1):
        raise ValueError("物流停滞时间必须小于高风险停滞时间")
    weights = [
        values.get("weight_timeliness", 0),
        values.get("weight_delay", 0),
        values.get("weight_quality", 0),
        values.get("weight_fulfillment", 0),
    ]
    if round(sum(weights), 2) != 100:
        raise ValueError("供应商评分权重之和必须等于 100%")
    for key, value in values.items():
        if value < 0:
            raise ValueError(f"{key} 不能为负数")
