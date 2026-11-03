import random
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models import (
    Alert,
    AlertAnalysis,
    DataSource,
    Inventory,
    Logistics,
    Material,
    OperationLog,
    PriceRecord,
    PurchaseOrder,
    RiskRule,
    RpaFile,
    RpaRun,
    RpaTask,
    Supplier,
    SystemSetting,
    WorkOrder,
    WorkOrderLog,
)
from app.services.alert_engine import make_alert, suggestions_for
from app.services.constants import DATA_CLOCK, DEFAULT_RULES, ROBOTS
from app.services.dify_service import mock_analysis
from app.services.kpi import (
    alert_summary,
    inventory_summary,
    logistics_summary,
    price_summary,
    purchase_summary,
    rpa_today_count,
    supplier_summary,
    work_order_summary,
)
from app.services.report_service import generate_report
from app.services.rules import apply_rules, inventory_reason, order_delay_days, price_reason
from app.services.settings_store import load_rules

STEMS = [
    "不锈钢板", "铝锭", "密封圈", "深沟球轴承", "伺服电机", "步进驱动器", "线束总成", "控制板",
    "电源模块", "显示模组", "接插件", "导轨", "定位销", "弹簧垫圈", "包装纸箱", "缓冲泡棉",
    "润滑脂", "塑料粒子", "滤波电容", "电阻排", "铜套", "铝型材", "紧固件", "传感器",
    "气缸", "电磁阀", "齿轮", "联轴器", "同步带", "散热片", "继电器", "端子台",
    "绝缘片", "标签耗材", "防尘塞", "线槽", "焊锡丝", "导热硅脂", "电池模组", "结构支架",
]
CITIES = ["苏州", "宁波", "青岛", "深圳", "东莞", "无锡", "杭州", "佛山", "厦门", "成都", "武汉", "合肥", "南京", "天津", "重庆", "烟台"]
INDUSTRIES = ["精密机械", "电子", "金属材料", "包装", "塑胶", "机电", "新材料", "汽车部件"]
WAREHOUSES = ["原料仓", "电子仓", "辅料仓", "标准件仓"]
SEVERE = [
    (0, 80, 10, 5, 0),
    (20, 100, 20, 5, 40),
    (40, 150, 20, 5, 60),
    (15, 80, 10, 5, 0),
    (24, 90, 12, 5, 30),
    (18, 70, 9, 5, 0),
    (25, 100, 10, 5, 20),
    (16, 80, 8, 5, 0),
]
HIGH_RATIOS = [0.12, 0.115, 0.13, 0.108, 0.125]
MID_RATIOS = [0.055, 0.061, 0.067, 0.072, 0.058, 0.064]
DOWN_RATIOS = [-0.038] * 7 + [-0.035]
DELETE_ORDER = [
    WorkOrderLog, WorkOrder, AlertAnalysis, Alert, RpaFile, RpaRun, RpaTask, PriceRecord, Logistics,
    PurchaseOrder, Inventory, Material, Supplier, DataSource, OperationLog, RiskRule, SystemSetting,
]


def _codes() -> list[str]:
    codes = ["RM-102", "RM-205"]
    number = 1
    while len(codes) < 1284:
        code = f"RM-{number:03d}"
        if code not in ("RM-102", "RM-205"):
            codes.append(code)
        number += 1
    return codes


def _category(code: str, index: int) -> str:
    if code == "RM-102":
        return "金属原料"
    if code == "RM-205":
        return "电子元件"
    return ["金属原料", "电子元件", "辅料", "标准件"][index % 4]


def _check(errors: list[str], condition: bool, message: str) -> None:
    if not condition:
        errors.append(message)


def _wipe(db: Session) -> None:
    from app.models import RiskReport

    db.query(RiskReport).delete(synchronize_session=False)
    for model in DELETE_ORDER:
        db.query(model).delete(synchronize_session=False)
    db.flush()


def _rules_and_settings(db: Session) -> None:
    for key, name, value, unit, description, group_name in DEFAULT_RULES:
        db.add(RiskRule(key=key, name=name, value=value, unit=unit, description=description, group_name=group_name))
    settings = {
        "data_date": "2026-11-02",
        "last_updated": "2026-11-02 08:45:12",
        "company": "星澜智造",
        "user_name": "供应链负责人",
        "user_title": "供应链负责人",
        "monitor_status": "监控正常",
    }
    for key, value in settings.items():
        db.add(SystemSetting(key=key, value=value))
    db.flush()


def _suppliers() -> list[Supplier]:
    high_rates = [78.0, 74.0, 76.0, 80.0, 73.0, 77.0, 75.0, 79.0]
    mid_rates = [86.0, 87.0, 88.0, 86.0, 89.0, 87.0, 88.0, 86.0]
    rows = []
    normal_index = 0
    for index in range(128):
        if index == 0:
            on_time, delays, quality, fulfillment, lead, category = 96.0, 1, 0, 94, 6, "金属原料"
            city, name = "苏州", "华东精密材料有限公司"
        elif 1 <= index <= 8:
            on_time, delays, quality, fulfillment, lead = high_rates[index - 1], 8, 4, 50, 5 if index == 1 else 7
            category = "电子元件" if index == 1 else "综合供应"
            city = "深圳" if index == 1 else CITIES[index % len(CITIES)]
            name = "华南电子科技有限公司" if index == 1 else f"{city}{INDUSTRIES[index % len(INDUSTRIES)]}有限公司"
        elif 9 <= index <= 16:
            on_time, delays, quality, fulfillment, lead = mid_rates[index - 9], 4, 2, 82, 6
            category, city = "综合供应", CITIES[index % len(CITIES)]
            name = f"{city}{INDUSTRIES[index % len(INDUSTRIES)]}有限公司"
        else:
            on_time = 94.8 if normal_index < 110 else 96.6
            normal_index += 1
            delays, quality, fulfillment, lead = 0, 0, 98, 5 + (index % 4)
            category, city = "综合供应", CITIES[index % len(CITIES)]
            name = f"{city}{INDUSTRIES[index % len(INDUSTRIES)]}有限公司"
        rows.append(
            Supplier(
                code=f"SUP-{index + 1:03d}",
                name=name,
                category=category,
                contact="商务专员",
                phone=f"138{index:08d}",
                city=city,
                address=f"{city}工业园区星澜路 {index + 1} 号",
                lead_time_days=lead,
                on_time_rate=on_time,
                delay_count=delays,
                quality_issues=quality,
                fulfillment_rate=fulfillment,
                order_count=0,
                materials_text="",
                risk_score=0,
                risk_level="低风险",
                score_detail={},
                last_cooperation_at=DATA_CLOCK - timedelta(days=index % 25),
            )
        )
    return rows


def _materials() -> list[Material]:
    rows = []
    for index, code in enumerate(_codes()):
        if code == "RM-102":
            name = "铜芯材料"
        elif code == "RM-205":
            name = "电子控制模组"
        else:
            name = f"{STEMS[index % len(STEMS)]}{code[-3:]}"
        rows.append(Material(code=code, name=name, category=_category(code, index), unit="件", spec="标准规格"))
    return rows


def _inventory_profile(index: int) -> tuple[float, float, float, int, float, str]:
    if index == 0:
        return 120, 200, 30, 6, 180, "原料仓"
    if index == 1:
        return 860, 400, 20, 5, 0, "电子仓"
    if 2 <= index <= 9:
        current, safety, daily, lead, transit = SEVERE[index - 2]
        return current, safety, daily, lead, transit, "原料仓"
    if 10 <= index <= 12:
        return 50, 100, 10, 6, 40, "原料仓"
    if 13 <= index <= 36:
        return 55, 100, 10, 4, 0, "辅料仓"
    if 37 <= index <= 98:
        return 140 + ((index - 37) % 20), 180, 8, 5, 0, "标准件仓"
    safety = 120 + (index % 8) * 10
    current = safety + 80 + (index % 25)
    daily = round(current / (14 + (index % 6)), 2)
    transit = 0 if index % 3 else 40
    return current, safety, daily, 5, transit, WAREHOUSES[index % 4]


def _inventories(materials: list[Material], suppliers: list[Supplier]) -> list[Inventory]:
    rows = []
    for index, material in enumerate(materials):
        current, safety, daily, lead, transit, warehouse = _inventory_profile(index)
        supplier = suppliers[0] if index == 0 else suppliers[1] if index == 1 else suppliers[index % 128]
        rows.append(
            Inventory(
                material_id=material.id,
                supplier_id=supplier.id,
                warehouse=warehouse,
                current_qty=current,
                safety_qty=safety,
                daily_consumption=daily,
                in_transit_qty=transit,
                lead_time_days=lead,
                available_days=0,
                eta_date=(DATA_CLOCK + timedelta(days=lead)).date() if transit else None,
                risk_level="正常",
                updated_at=DATA_CLOCK,
                consumption_30d=[round(daily * (0.9 + (day % 5) * 0.05), 2) for day in range(30)],
            )
        )
    return rows


def _po_status(index: int) -> str:
    if index < 18:
        return "延期"
    if index < 34:
        return "待确认"
    if index < 64:
        return "采购中"
    if index < 92:
        return "生产中"
    if index < 124:
        return "运输中"
    if index < 144:
        return "部分到货"
    return "已完成"


def _po_dates(index: int, status: str):
    if status == "延期":
        if index == 0:
            return datetime(2026, 11, 1).date(), datetime(2026, 11, 5).date()
        delay = 3 if index < 5 else (2 if index % 2 else 1)
        plan = datetime(2026, 10, 18 + (index % 8)).date()
        return plan, plan + timedelta(days=delay)
    if status == "已完成":
        plan = datetime(2026, 10, 1 + (index % 27)).date()
        return plan, plan
    plan = datetime(2026, 11, 6 + (index % 18)).date()
    return plan, plan


def _amounts() -> list[int]:
    rng = random.Random(20261102)
    raw = [rng.randint(6000, 32000) for _ in range(532)]
    total_raw = sum(raw)
    target = 8_620_000
    scaled = [int(value * target / total_raw) for value in raw]
    for index, value in enumerate(scaled):
        if value < 1000:
            scaled[index] = 1000
    diff = target - sum(scaled)
    scaled[-1] += diff
    if scaled[-1] < 1000:
        need = 1000 - scaled[-1]
        scaled[-1] = 1000
        for index in range(len(scaled) - 1):
            spare = scaled[index] - 1000
            take = min(spare, need)
            scaled[index] -= take
            need -= take
            if need == 0:
                break
    return scaled


def _orders(materials: list[Material], suppliers: list[Supplier]) -> list[PurchaseOrder]:
    amounts = _amounts()
    rows = []
    for index in range(532):
        status = _po_status(index)
        plan, eta = _po_dates(index, status)
        qty = 500 if index == 0 else 100 + (index % 40) * 25
        if status == "已完成":
            delivered = qty
        elif status == "部分到货":
            delivered = round(qty * 0.45, 2)
        else:
            delivered = 0
        supplier = suppliers[0] if index == 0 else suppliers[index % 128]
        material = materials[0] if index == 0 else materials[(index * 3) % 1284]
        code = "PO-20261101-001" if index == 0 else f"PO-202610{(index % 27) + 1:02d}-{index:03d}"
        rows.append(
            PurchaseOrder(
                code=code,
                supplier_id=supplier.id,
                material_id=material.id,
                qty=qty,
                delivered_qty=delivered,
                plan_arrival=plan,
                eta_arrival=eta,
                amount=amounts[index],
                status=status,
                risk_level="正常",
                created_at=datetime.combine(plan, datetime.min.time()) - timedelta(days=7),
            )
        )
    return rows


def _fill_supplier_materials(suppliers: list[Supplier], orders: list[PurchaseOrder], materials: list[Material]) -> None:
    by_id = {item.id: item for item in materials}
    names: dict[int, list[str]] = defaultdict(list)
    counts: dict[int, int] = defaultdict(int)
    for order in orders:
        counts[order.supplier_id] += 1
        name = by_id[order.material_id].name
        if name not in names[order.supplier_id]:
            names[order.supplier_id].append(name)
    for supplier in suppliers:
        supplier.order_count = counts.get(supplier.id, 0)
        supplier.materials_text = "、".join(names.get(supplier.id, [])[:3]) or "多品类物料"


def _log_status(index: int) -> str:
    if index < 18:
        return "异常"
    if index < 146:
        return "运输中"
    if index < 186:
        return "待发货"
    if index < 216:
        return "到达中转站"
    if index < 256:
        return "派送中"
    return "已到货"


def _stale_hours(index: int) -> float:
    special = {0: 56, 1: 60, 2: 50, 3: 52, 4: 54, 5: 64, 6: 68}
    if index in special:
        return special[index]
    if index < 18:
        return 12
    return 2 + (index % 8)


def _duration(index: int) -> float:
    if index < 300:
        return 3.5
    if index < 380:
        return 4.0
    if index < 385:
        return 3.0
    return 4.6


def _node(index: int, status: str) -> str:
    if index == 0:
        return "杭州中转中心"
    return {
        "待发货": "供应商仓库",
        "运输中": "干线运输",
        "到达中转站": "区域中转站",
        "派送中": "目的城市派送",
        "已到货": "星澜智造收货仓",
        "异常": "运输节点异常",
    }[status]


def _logistics(orders: list[PurchaseOrder]) -> list[Logistics]:
    carriers = ["德邦物流", "顺丰速运", "京东物流", "跨越速运", "安能物流"]
    rows = []
    for index in range(386):
        status = _log_status(index)
        order = orders[index % len(orders)]
        stale = _stale_hours(index)
        shipped = None if status == "待发货" else DATA_CLOCK - timedelta(days=_duration(index))
        if index == 0:
            shipped = datetime(2026, 10, 29, 9, 20, 0)
        eta = datetime(2026, 11, 8, 18, 0, 0) if index == 0 else DATA_CLOCK + timedelta(days=2)
        code = "LOG-20261102-001" if index == 0 else f"LOG-202610{(index % 27) + 1:02d}-{index:03d}"
        rows.append(
            Logistics(
                code=code,
                purchase_order_id=order.id,
                supplier_id=order.supplier_id,
                material_id=order.material_id,
                carrier="德邦物流" if index == 0 else carriers[index % len(carriers)],
                shipped_at=shipped,
                eta=eta,
                current_node=_node(index, status),
                last_updated_at=DATA_CLOCK - timedelta(hours=stale),
                status=status,
                risk_level="正常",
                stale_hours=0,
                duration_days=_duration(index),
            )
        )
    return rows


def _history(code: str, previous: float, current: float) -> list[float]:
    if code == "RM-205":
        return [92, 95, 97, 100, 108.6]
    start = round(previous * 0.97, 2)
    return [start, round((start + previous) / 2, 2), previous, previous, current]


def _prices(materials: list[Material], suppliers: list[Supplier]) -> list[PriceRecord]:
    rows = []
    for index, material in enumerate(materials):
        monitored = False
        ratio = 0.0
        previous = round(40 + (index % 30) * 3.5, 2)
        updated = DATA_CLOCK - timedelta(hours=index % 20)
        supplier = suppliers[index % 128]
        if material.code == "RM-205":
            monitored, ratio, previous, updated, supplier = True, 0.086, 100, datetime(2026, 11, 2, 7, 40, 0), suppliers[1]
        elif 200 <= index <= 204:
            monitored, ratio, previous = True, HIGH_RATIOS[index - 200], 100
        elif 205 <= index <= 210:
            monitored, ratio, previous = True, MID_RATIOS[index - 205], 100
        elif 211 <= index <= 218:
            monitored, ratio, previous = True, DOWN_RATIOS[index - 211], 100
        elif 219 <= index <= 284:
            monitored, ratio, previous = True, 0, round(60 + (index % 15), 2)
        current = round(previous * (1 + ratio), 2)
        rows.append(
            PriceRecord(
                material_id=material.id,
                supplier_id=supplier.id,
                current_price=current,
                previous_price=previous,
                change_amount=round(current - previous, 2),
                change_ratio=0,
                risk_level="正常",
                updated_at=updated,
                monitored=monitored,
                history=_history(material.code, previous, current),
            )
        )
    return rows


def _dates() -> list[datetime]:
    def block(day: datetime, count: int) -> list[datetime]:
        return [day + timedelta(minutes=10 * i) for i in range(count)]

    return (
        block(datetime(2026, 11, 2, 8, 2, 0), 11)
        + block(datetime(2026, 11, 1, 9, 0, 0), 5)
        + block(datetime(2026, 10, 31, 9, 0, 0), 5)
        + block(datetime(2026, 10, 30, 9, 0, 0), 6)
        + block(datetime(2026, 10, 29, 9, 0, 0), 6)
        + block(datetime(2026, 10, 28, 9, 0, 0), 5)
        + block(datetime(2026, 10, 27, 9, 0, 0), 4)
    )


def _statuses() -> list[str]:
    return ["待处理"] * 5 + ["待处理"] * 8 + ["处理中"] * 5 + ["待处理"] * 5 + ["处理中"] * 7 + ["已处理"] * 12


def _related(material_id: int, orders: list[PurchaseOrder], logistics: list[Logistics], suppliers: list[Supplier], supplier_id: int):
    order = next((item for item in orders if item.material_id == material_id and item.status != "已完成"), None)
    waybill = next((item for item in logistics if item.material_id == material_id), None)
    supplier = next(item for item in suppliers if item.id == supplier_id)
    return order, waybill, supplier


def _build_alerts(db: Session, materials, inventories, orders, logistics, suppliers) -> list[Alert]:
    rules = load_rules(db)
    inv_by_material = {item.material_id: item for item in inventories}
    delayed = [item for item in orders if item.status == "延期"]
    levels = ["高风险"] * 5 + ["中风险"] * 13 + ["低风险"] * 24
    statuses = _statuses()
    dates = _dates()
    specs: list[tuple] = [
        ("库存不足", "inventory", materials[0]),
        ("库存缺货", "inventory", materials[2]),
        ("采购延期", "purchase_order", orders[0]),
        ("供应商风险", "supplier", suppliers[1]),
        ("价格异常", "price", materials[200]),
        ("价格异常", "price", materials[1]),
        ("物流停滞", "logistics", logistics[0]),
    ]
    specs.extend(("物流停滞", "logistics", logistics[index]) for index in range(1, 7))
    specs.extend(
        [
            ("采购延期", "purchase_order", delayed[5]),
            ("供应商延期", "supplier", suppliers[9]),
            ("库存不足", "inventory", materials[10]),
            ("供应商风险", "supplier", suppliers[10]),
            ("价格异常", "price", materials[205]),
        ]
    )
    specs.extend(("库存不足", "inventory", materials[37 + index]) for index in range(10))
    specs.extend(("价格异常", "price", materials[211 + index]) for index in range(5))
    one_day = [item for item in delayed if order_delay_days(item.plan_arrival, item.eta_arrival) == 1]
    specs.extend(("采购延期", "purchase_order", one_day[index]) for index in range(4))
    specs.extend(("供应商延期", "supplier", suppliers[11 + index]) for index in range(3))
    specs.extend(("供应商风险", "supplier", suppliers[14 + index]) for index in range(2))
    if len(specs) != 42:
        raise RuntimeError(f"异常脚本数量不是 42，而是 {len(specs)}")

    alerts = []
    for index, (alert_type, object_type, target) in enumerate(specs):
        level = levels[index]
        status = statuses[index]
        found = dates[index]
        if object_type == "inventory":
            inv = inv_by_material[target.id]
            order, waybill, supplier = _related(target.id, orders, logistics, suppliers, inv.supplier_id)
            days = round(inv.available_days, 2)
            description = (
                f"{target.code} {target.name} 当前库存 {inv.current_qty:g}，安全库存 {inv.safety_qty:g}，"
                f"日均消耗 {inv.daily_consumption:g}，可用约 {days:g} 天，供应商预计 {inv.lead_time_days} 天到货。"
            )
            cause = inventory_reason(inv, rules)
            snapshot = {
                "current_qty": inv.current_qty,
                "safety_qty": inv.safety_qty,
                "daily_consumption": inv.daily_consumption,
                "available_days": days,
                "lead_time_days": inv.lead_time_days,
                "in_transit_qty": inv.in_transit_qty,
                "warehouse": inv.warehouse,
            }
            object_code, object_name = target.code, f"{target.code} {target.name}"
            po_code, supplier_code, log_code = order.code if order else "", supplier.code, waybill.code if waybill else ""
            rule_name = "库存可用天数规则"
        elif object_type == "purchase_order":
            delay = order_delay_days(target.plan_arrival, target.eta_arrival)
            material = next(item for item in materials if item.id == target.material_id)
            supplier = next(item for item in suppliers if item.id == target.supplier_id)
            waybill = next((item for item in logistics if item.purchase_order_id == target.id), None)
            description = f"{target.code} 计划 {target.plan_arrival.isoformat()} 到货，预计 {target.eta_arrival.isoformat()} 到货，延期 {delay} 天。"
            cause = description
            snapshot = {"qty": target.qty, "delivered_qty": target.delivered_qty, "delay_days": delay, "amount": target.amount, "material_code": material.code}
            object_code, object_name = target.code, f"{target.code} {material.name}"
            po_code, supplier_code, log_code = target.code, supplier.code, waybill.code if waybill else ""
            rule_name = "采购延期规则"
        elif object_type == "supplier":
            description = f"{target.name} 准时率 {target.on_time_rate:g}%，历史延期 {target.delay_count} 次，质量异常 {target.quality_issues} 次，风险评分 {target.risk_score:g}。"
            cause = description
            snapshot = {"on_time_rate": target.on_time_rate, "delay_count": target.delay_count, "quality_issues": target.quality_issues, "risk_score": target.risk_score, "score_detail": target.score_detail}
            object_code, object_name = target.code, target.name
            po_code, supplier_code, log_code = "", target.code, ""
            rule_name = "供应商风险评分"
        elif object_type == "logistics":
            material = next(item for item in materials if item.id == target.material_id)
            supplier = next(item for item in suppliers if item.id == target.supplier_id)
            order = next(item for item in orders if item.id == target.purchase_order_id)
            description = f"{target.code} 已 {target.stale_hours:g} 小时没有物流更新，当前节点 {target.current_node}。"
            cause = f"超过 {rules['logistics_stall_hours']:g} 小时没有物流更新，记为物流停滞。"
            snapshot = {"stale_hours": target.stale_hours, "status": target.status, "current_node": target.current_node, "carrier": target.carrier, "material_code": material.code}
            object_code, object_name = target.code, f"{target.code} {material.name}"
            po_code, supplier_code, log_code = order.code, supplier.code, target.code
            rule_name = "物流停滞规则"
        else:
            price = next(item for item in db.query(PriceRecord).filter(PriceRecord.material_id == target.id))
            supplier = next(item for item in suppliers if item.id == price.supplier_id)
            order = next((item for item in orders if item.material_id == target.id), None)
            description = price_reason(price.current_price, price.previous_price, price.change_ratio, rules)
            cause = description
            snapshot = {"current_price": price.current_price, "previous_price": price.previous_price, "change_ratio": price.change_ratio, "supplier_name": supplier.name}
            object_code, object_name = target.code, f"{target.code} {target.name}"
            po_code, supplier_code, log_code = order.code if order else "", supplier.code, ""
            rule_name = "价格上涨规则"
        alerts.append(
            make_alert(
                db,
                code=f"ALT-20261102-{index + 1:03d}",
                alert_type=alert_type,
                risk_level=level,
                object_type=object_type,
                object_code=object_code,
                object_name=object_name,
                description=description,
                discovered_at=found,
                status=status,
                rule_name=rule_name,
                rule_detail=cause,
                cause=cause,
                related_po_code=po_code,
                related_supplier_code=supplier_code,
                related_logistics_code=log_code,
                snapshot=snapshot,
            )
        )
    db.flush()
    return alerts


def _seed_analyses(db: Session, alerts: list[Alert]) -> None:
    number = 1
    for alert in alerts:
        if alert.status != "已处理":
            continue
        result = mock_analysis(alert, {"snapshot": alert.snapshot, "description": alert.description})
        moment = alert.discovered_at + timedelta(hours=2)
        db.add(
            AlertAnalysis(
                code=f"AN-20261031-{number:03d}",
                alert_id=alert.id,
                analysis_type=alert.alert_type,
                risk_level=result["risk_level"],
                summary=result["summary"],
                root_causes=result["root_causes"],
                impact=result["impact"],
                recommendations=result["recommendations"],
                verification_questions=result["verification_questions"],
                confidence=result["confidence"],
                analyzed_at=moment,
                status="已完成",
                provider="mock",
                raw_text="",
            )
        )
        alert.ai_status = "已分析"
        number += 1
    db.flush()


def _work_orders(db: Session, alerts: list[Alert]) -> None:
    pending = [item for item in alerts if item.status == "待处理" and item.object_code != "RM-102"]
    processing = [item for item in alerts if item.status == "处理中"]
    done = [item for item in alerts if item.status == "已处理"]
    plan: list[tuple[Alert, str, int]] = []
    plan.extend((item, "待处理", 0) for item in pending)
    plan.append((pending[0], "待处理", 0))
    plan.extend((item, "处理中", 45) for item in processing)
    plan.extend((item, "待确认", 80) for item in done[:6])
    plan.extend((item, "已完成", 100) for item in done)
    plan.extend((done[index % len(done)], "已完成", 100) for index in range(116))
    minutes = [240] * 96 + [288] * 32
    minute_index = 0
    dept_owner = {
        "库存不足": ("仓储部", "陈敏"),
        "库存缺货": ("仓储部", "陈敏"),
        "采购延期": ("采购部", "王磊"),
        "供应商延期": ("采购部", "王磊"),
        "供应商风险": ("采购部", "王磊"),
        "物流停滞": ("物流部", "周宁"),
        "价格异常": ("采购部", "李倩"),
    }
    for seq, (alert, status, progress) in enumerate(plan, start=1):
        department, owner = dept_owner.get(alert.alert_type, ("供应链管理部", "供应链负责人"))
        created = alert.discovered_at + timedelta(minutes=20 + seq % 15)
        if status == "已完成" and seq > 40:
            created = datetime(2026, 9, 1, 9, 0, 0) + timedelta(hours=seq)
        handling = None
        closed = None
        if status == "已完成":
            handling = minutes[minute_index]
            minute_index += 1
            closed = created + timedelta(minutes=handling)
        order = WorkOrder(
            code=f"WO-202610{(seq % 27) + 1:02d}-{seq:03d}",
            alert_id=alert.id,
            risk_level=alert.risk_level,
            alert_type=alert.alert_type,
            department=department,
            owner=owner,
            created_at=created,
            due_at=created + timedelta(hours=24),
            closed_at=closed,
            status=status,
            progress=progress,
            opinion="已按监控结果登记，等待业务确认。" if status != "待处理" else "",
            attachments=[],
            handling_minutes=handling,
        )
        db.add(order)
        db.flush()
        db.add(WorkOrderLog(work_order_id=order.id, action="创建工单", operator="供应链负责人", content=f"由异常 {alert.code} 生成", created_at=created))
        if status != "待处理":
            db.add(WorkOrderLog(work_order_id=order.id, action="更新进度", operator=owner, content=f"当前状态 {status}", created_at=created + timedelta(minutes=30)))
    db.flush()


def _rpa(db: Session) -> None:
    triggers = ["定时", "手动", "文件触发"]
    types = list(ROBOTS)
    for index in range(12):
        task_type = types[index % 4]
        robot, title = ROBOTS[task_type]
        start = datetime(2026, 11, 2, 7, 10, 0) + timedelta(minutes=8 * index)
        duration = 45 + index * 3
        task = RpaTask(
            code=f"TASK-20261102-{index + 1:03d}",
            name=title,
            robot_name=robot,
            task_type=task_type,
            trigger_mode=triggers[index % 3],
            status="成功",
            priority="HIGH" if task_type == "COLLECT_INVENTORY" else "NORMAL",
            started_at=start,
            finished_at=start + timedelta(seconds=duration),
            duration_sec=duration,
            result="成功",
            output_file=f"{task_type.lower()}_20261102_{index + 1:02d}.csv",
            created_at=start,
            step_logs=[{"time": start.strftime("%Y-%m-%d %H:%M:%S"), "message": "历史任务已归档"}],
            result_imported=True,
            message="演示历史任务，结果已归档",
        )
        db.add(task)
        db.flush()
        db.add(RpaRun(task_id=task.id, status="成功", started_at=start, finished_at=task.finished_at, log="历史归档"))
    db.flush()


def _sources(db: Session) -> None:
    rows = [
        ("企业采购系统", "采购系统", "每日", 532, "采购部", "同步采购订单、供应商和价格"),
        ("企业 ERP", "ERP", "每日", 1284, "信息部", "同步物料主数据"),
        ("仓储 WMS", "WMS", "每小时", 1284, "仓储部", "同步库存和出入库"),
        ("供应商协同平台", "供应商系统", "每日", 128, "采购部", "同步供应商档案和交付表现"),
        ("物流跟踪平台", "物流系统", "每小时", 386, "物流部", "同步运单节点"),
        ("价格 Excel 台账", "Excel", "每周", 86, "采购部", "补充重点物料价格"),
        ("库存 CSV 快照", "CSV", "每日", 1284, "仓储部", "接收 RPA 导出的库存文件"),
        ("影刀 RPA 采集", "RPA", "每日", 12, "供应链管理部", "通过 trigger/result 目录交换任务"),
        ("外部行情 API", "API", "每日", 86, "采购部", "参考市场价格，当前为 Mock"),
    ]
    for index, (name, source_type, frequency, count, owner, description) in enumerate(rows):
        moment = DATA_CLOCK - timedelta(minutes=5 if index == 0 else 20 + index)
        db.add(
            DataSource(
                name=name,
                source_type=source_type,
                status="正常",
                last_sync_at=moment,
                frequency=frequency,
                record_count=count,
                owner=owner,
                description=description,
                sync_mode="Mock 同步",
                error_log="",
                sync_logs=[
                    {"time": (moment - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"), "result": "成功", "message": "同步完成"},
                    {"time": moment.strftime("%Y-%m-%d %H:%M:%S"), "result": "成功", "message": f"写入 {count} 条"},
                ],
            )
        )
    db.flush()


def _logs(db: Session) -> None:
    samples = [
        ("初始化演示数据", "SCIA", "生成 128 家供应商、1284 项物料和 42 条异常"),
        ("规则引擎扫描", "RM-102", "可用 4 天，供应商 6 天到货，生成高风险库存异常"),
        ("规则引擎扫描", "RM-205", "价格上涨 8.6%，生成中风险价格异常"),
        ("规则引擎扫描", "LOG-20261102-001", "56 小时未更新，生成物流停滞异常"),
        ("刷新监控快照", "SCIA", "数据日期 2026-11-02"),
    ]
    for index, (action, obj, detail) in enumerate(samples):
        db.add(
            OperationLog(
                username="供应链负责人",
                action=action,
                object_code=obj,
                result="成功",
                detail=detail,
                created_at=DATA_CLOCK - timedelta(minutes=20 - index),
            )
        )
    db.flush()


def _expect(db: Session) -> None:
    errors: list[str] = []
    inventory = inventory_summary(db)
    purchase = purchase_summary(db)
    supplier = supplier_summary(db)
    logistics = logistics_summary(db)
    price = price_summary(db)
    alerts = alert_summary(db)
    work_orders = work_order_summary(db)
    _check(errors, supplier["total"] == 128, f"供应商 {supplier['total']}")
    _check(errors, inventory["total"] == 1284, f"物料 {inventory['total']}")
    _check(errors, purchase["total"] == 532, f"采购订单 {purchase['total']}")
    _check(errors, purchase["pending_delivery"] == 126, f"待交付 {purchase['pending_delivery']}")
    _check(errors, purchase["delayed"] == 18, f"延期 {purchase['delayed']}")
    _check(errors, purchase["delay_rate"] == 3.4, f"延期率 {purchase['delay_rate']}")
    _check(errors, purchase["amount"] == 8620000, f"金额 {purchase['amount']}")
    _check(errors, inventory["insufficient"] == 36, f"库存不足 {inventory['insufficient']}")
    _check(errors, inventory["severe"] == 8, f"严重不足 {inventory['severe']}")
    _check(errors, inventory["health_rate"] == 92.4, f"健康率 {inventory['health_rate']}")
    _check(errors, inventory["stockout_soon"] == 12, f"预计缺货 {inventory['stockout_soon']}")
    _check(errors, supplier["high_risk"] == 8, f"高风险供应商 {supplier['high_risk']}")
    _check(errors, supplier["avg_on_time_rate"] == 93.2, f"准时率 {supplier['avg_on_time_rate']}")
    _check(errors, supplier["delay_suppliers"] == 17, f"延期供应商 {supplier['delay_suppliers']}")
    _check(errors, logistics["total"] == 386, f"物流 {logistics['total']}")
    _check(errors, logistics["in_transit"] == 128, f"运输中 {logistics['in_transit']}")
    _check(errors, logistics["exceptions"] == 18, f"物流异常 {logistics['exceptions']}")
    _check(errors, logistics["stalled"] == 7, f"停滞 {logistics['stalled']}")
    _check(errors, logistics["avg_duration_days"] == 3.6, f"平均时长 {logistics['avg_duration_days']}")
    _check(errors, price["monitored"] == 86, f"监控物料 {price['monitored']}")
    _check(errors, price["up"] == 12, f"上涨 {price['up']}")
    _check(errors, price["down"] == 8, f"下降 {price['down']}")
    _check(errors, price["abnormal"] == 5, f"价格异常 {price['abnormal']}")
    _check(errors, abs(price["avg_change_ratio"] - 0.038) < 0.0005, f"成本变化 {price['avg_change_ratio']}")
    _check(errors, alerts["total"] == 42 and alerts["high"] == 5 and alerts["medium"] == 13 and alerts["low"] == 24, str(alerts))
    _check(errors, alerts["pending"] == 18, f"待处理异常 {alerts['pending']}")
    _check(errors, work_orders["total"] == 164, f"工单 {work_orders['total']}")
    _check(errors, work_orders["pending"] == 18 and work_orders["processing"] == 12 and work_orders["confirming"] == 6 and work_orders["done"] == 128, str(work_orders))
    _check(errors, work_orders["avg_hours"] == 4.2, f"处理时长 {work_orders['avg_hours']}")
    _check(errors, rpa_today_count(db) == 12, f"RPA {rpa_today_count(db)}")
    rm102 = db.query(Inventory).join(Material).filter(Material.code == "RM-102").one()
    _check(errors, rm102.current_qty == 120 and rm102.safety_qty == 200 and rm102.daily_consumption == 30, "RM-102 数量不对")
    _check(errors, abs(rm102.available_days - 4) < 0.01 and rm102.risk_level == "高风险" and rm102.lead_time_days == 6, f"RM-102 风险 {rm102.available_days} {rm102.risk_level}")
    price_row = db.query(PriceRecord).join(Material).filter(Material.code == "RM-205").one()
    supplier = db.get(Supplier, price_row.supplier_id)
    _check(errors, price_row.current_price == 108.6 and price_row.previous_price == 100 and price_row.risk_level == "中风险", f"RM-205 {price_row.current_price} {price_row.risk_level}")
    _check(errors, supplier is not None and supplier.name == "华南电子科技有限公司", "RM-205 供应商不对")
    waybill = db.query(Logistics).filter(Logistics.code == "LOG-20261102-001").one()
    _check(errors, waybill.stale_hours == 56 and waybill.risk_level == "中风险", f"物流 {waybill.stale_hours} {waybill.risk_level}")
    rm_alert = db.query(Alert).filter(Alert.object_code == "RM-102", Alert.alert_type == "库存不足").one()
    _check(errors, rm_alert.status == "待处理" and rm_alert.risk_level == "高风险", "RM-102 异常状态不对")
    _check(errors, db.query(WorkOrder).filter(WorkOrder.alert_id == rm_alert.id).count() == 0, "RM-102 不应预置工单")
    _check(errors, suggestions_for("库存不足")[0] != "", "建议为空")
    if errors:
        raise RuntimeError("演示数据校验失败：\n" + "\n".join(errors))


def seed(db: Session, force: bool = False) -> None:
    if not force and db.query(Supplier).count():
        return
    if force:
        _wipe(db)
    _rules_and_settings(db)
    suppliers = _suppliers()
    db.add_all(suppliers)
    db.flush()
    materials = _materials()
    db.add_all(materials)
    db.flush()
    inventories = _inventories(materials, suppliers)
    db.add_all(inventories)
    db.flush()
    orders = _orders(materials, suppliers)
    db.add_all(orders)
    db.flush()
    _fill_supplier_materials(suppliers, orders, materials)
    logistics = _logistics(orders)
    db.add_all(logistics)
    db.flush()
    prices = _prices(materials, suppliers)
    db.add_all(prices)
    db.flush()
    apply_rules(db)
    db.flush()
    alerts = _build_alerts(db, materials, inventories, orders, logistics, suppliers)
    _seed_analyses(db, alerts)
    _work_orders(db, alerts)
    _rpa(db)
    _sources(db)
    _logs(db)
    generate_report(db, "daily", at=DATA_CLOCK)
    _expect(db)
    db.commit()


def seed_if_empty(db: Session) -> None:
    seed(db, force=False)
