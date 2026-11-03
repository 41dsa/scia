import csv
import io
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.models import Inventory, Logistics, Material, PriceRecord, PurchaseOrder, Supplier
from app.services.alert_engine import detect_inventory_codes, make_alert, next_numbered_code, open_alert_exists
from app.services.rules import apply_rules, order_delay_days, price_reason
from app.services.settings_store import add_log, load_rules, now

MAX_ROWS = 20000
DATA_TYPES = {
    "inventory": "库存",
    "purchase_orders": "采购订单",
    "suppliers": "供应商",
    "logistics": "物流",
    "prices": "价格",
}
FIELD_ALIASES = {
    "inventory": {
        "material_code": ("material_code", "物料编号", "物料编码", "物料代码", "物料号", "料号", "sku"),
        "material_name": ("material_name", "物料名称", "品名"),
        "current_qty": ("current_qty", "当前库存", "库存数量", "现存量", "结存数量", "在库数量", "库存数", "库存", "数量"),
        "safety_qty": ("safety_qty", "安全库存"),
        "daily_consumption": ("daily_consumption", "日均消耗", "日消耗"),
        "in_transit_qty": ("in_transit_qty", "在途数量", "在途"),
        "lead_time_days": ("lead_time_days", "到货天数", "交期"),
        "warehouse": ("warehouse", "仓库"),
        "supplier_code": ("supplier_code", "供应商编号", "供应商编码", "供应商代码"),
        "supplier_name": ("supplier_name", "供应商名称", "供应商"),
    },
    "purchase_orders": {
        "code": ("code", "订单编号", "采购订单号", "采购订单", "采购单号", "订单号"),
        "material_code": ("material_code", "物料编号", "物料编码", "物料代码", "物料号", "料号"),
        "material_name": ("material_name", "物料名称", "品名"),
        "supplier_code": ("supplier_code", "供应商编号", "供应商编码", "供应商代码"),
        "supplier_name": ("supplier_name", "供应商名称", "供应商"),
        "status": ("status", "订单状态", "状态"),
        "plan_arrival": ("plan_arrival", "计划到货日期", "计划到货"),
        "eta_arrival": ("eta_arrival", "预计到货日期", "预计到货"),
        "qty": ("qty", "采购数量", "数量"),
        "delivered_qty": ("delivered_qty", "已交付", "已到货"),
        "amount": ("amount", "订单金额", "金额"),
    },
    "suppliers": {
        "code": ("code", "供应商编号", "供应商编码", "供应商代码"),
        "name": ("name", "供应商名称", "供应商"),
        "on_time_rate": ("on_time_rate", "准时交付率", "准时率"),
        "delay_count": ("delay_count", "历史延期", "延期次数"),
        "quality_issues": ("quality_issues", "质量异常"),
        "fulfillment_rate": ("fulfillment_rate", "订单履约", "履约率"),
        "lead_time_days": ("lead_time_days", "交期", "到货天数"),
    },
    "logistics": {
        "code": ("code", "物流单号", "运单号", "运单编号"),
        "purchase_order_code": ("purchase_order_code", "采购订单", "采购订单号", "订单编号", "订单号"),
        "material_code": ("material_code", "物料编号", "物料编码", "物料代码", "物料号", "料号"),
        "material_name": ("material_name", "物料名称", "品名"),
        "supplier_code": ("supplier_code", "供应商编号", "供应商编码", "供应商代码"),
        "supplier_name": ("supplier_name", "供应商名称", "供应商"),
        "status": ("status", "运输状态", "状态"),
        "current_node": ("current_node", "当前节点"),
        "last_updated_at": ("last_updated_at", "最后更新时间", "更新时间"),
        "shipped_at": ("shipped_at", "发货时间"),
        "eta": ("eta", "预计到达", "预计到达时间"),
    },
    "prices": {
        "material_code": ("material_code", "物料编号", "物料编码", "物料代码", "物料号", "料号", "sku"),
        "material_name": ("material_name", "物料名称", "品名"),
        "supplier_code": ("supplier_code", "供应商编号", "供应商编码", "供应商代码"),
        "supplier_name": ("supplier_name", "供应商名称", "供应商"),
        "current_price": ("current_price", "当前采购价格", "当前价格", "采购价格", "单价"),
        "previous_price": ("previous_price", "上次采购价格", "上次价格"),
    },
}
IDENTITY = {
    "inventory": "material_code",
    "purchase_orders": "code",
    "suppliers": "code",
    "logistics": "code",
    "prices": "material_code",
}


def decode_csv(content: bytes, data_type: str) -> list[dict]:
    text = None
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeError:
            continue
    if text is None:
        raise ValueError("文件编码无法解析，请使用 UTF-8 或 GBK")
    return _records_from_rows(csv.reader(io.StringIO(text)), data_type)


def _cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.hour == value.minute == value.second == 0:
            return value.strftime("%Y-%m-%d")
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _compact(value: str) -> str:
    return "".join(str(value).replace("\u3000", "").split()).lower()


def _alias_map(data_type: str) -> dict[str, str]:
    mapping = {}
    for field, aliases in FIELD_ALIASES[data_type].items():
        for alias in aliases:
            mapping[_compact(alias)] = field
    return mapping


def _records_from_rows(rows, data_type: str) -> list[dict]:
    matrix = []
    for raw in rows:
        texts = [_cell_text(item) for item in raw]
        if any(texts):
            matrix.append(texts)
    if not matrix:
        raise ValueError("文件里没有数据")
    aliases = _alias_map(data_type)
    identity_keys = {_compact(name) for name in FIELD_ALIASES[data_type][IDENTITY[data_type]]}
    header_index = None
    best = 0
    for index, texts in enumerate(matrix[:40]):
        keys = {_compact(item) for item in texts if item}
        hits = len(keys & set(aliases))
        if hits > best and keys & identity_keys:
            best = hits
            header_index = index
    if header_index is None:
        raise ValueError("没有识别到表头，请包含物料编号、订单编号、供应商编号或物流单号")
    header = matrix[header_index]
    records = []
    for texts in matrix[header_index + 1 :]:
        record = {}
        for index, name in enumerate(header):
            if not name:
                continue
            record[name] = texts[index] if index < len(texts) else ""
        if any(record.values()):
            records.append(record)
    if not records:
        raise ValueError("表头下面没有数据行")
    return records


def decode_xlsx(content: bytes, data_type: str) -> list[dict]:
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError("Excel 文件无法读取，请确认文件未损坏") from exc
    last_error = ValueError("Excel 中没有可导入的数据")
    try:
        for sheet in workbook.worksheets:
            try:
                return _records_from_rows(sheet.iter_rows(values_only=True), data_type)
            except ValueError as exc:
                last_error = exc
    finally:
        workbook.close()
    raise last_error


def decode_xls(content: bytes, data_type: str) -> list[dict]:
    import xlrd
    from xlrd import xldate_as_datetime

    try:
        book = xlrd.open_workbook(file_contents=content)
    except Exception as exc:
        raise ValueError("Excel 文件无法读取，请确认文件未损坏") from exc
    last_error = ValueError("Excel 中没有可导入的数据")
    for sheet in book.sheets():
        rows = []
        for row_index in range(sheet.nrows):
            values = []
            for col_index in range(sheet.ncols):
                cell = sheet.cell(row_index, col_index)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    values.append(xldate_as_datetime(cell.value, book.datemode))
                elif cell.ctype == xlrd.XL_CELL_NUMBER:
                    values.append(cell.value)
                elif cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    values.append(None)
                else:
                    values.append(cell.value)
            rows.append(values)
        try:
            return _records_from_rows(rows, data_type)
        except ValueError as exc:
            last_error = exc
    raise last_error


def read_upload(filename: str, content: bytes, data_type: str) -> tuple[str, list[dict]]:
    lowered = filename.lower()
    if lowered.endswith(".csv"):
        decoder = decode_csv
    elif lowered.endswith(".xlsx"):
        decoder = decode_xlsx
    elif lowered.endswith(".xls"):
        decoder = decode_xls
    else:
        raise ValueError("请上传 CSV 或 Excel 文件（.csv、.xlsx、.xls）")
    try:
        return data_type, decoder(content, data_type)
    except ValueError as first_error:
        matches = []
        for other in DATA_TYPES:
            if other == data_type:
                continue
            try:
                matches.append((other, decoder(content, other)))
            except ValueError:
                continue
        if len(matches) == 1:
            return matches[0]
        raise first_error


def _clean(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def normalize_row(data_type: str, raw: dict) -> dict:
    indexed = {}
    for key, value in raw.items():
        cleaned = _clean(value)
        if not _clean(key) or not cleaned:
            continue
        indexed[_compact(key)] = cleaned
    normalized = {}
    for field, aliases in FIELD_ALIASES[data_type].items():
        for alias in aliases:
            found = indexed.get(_compact(alias))
            if found:
                normalized[field] = found
                break
    return normalized


def _number(value: str, label: str) -> float:
    cleaned = value.replace(",", "").replace("，", "").replace("¥", "").replace("%", "").strip()
    try:
        return float(cleaned)
    except ValueError as exc:
        raise ValueError(f"{label} 无法解析：{value}") from exc


def _datetime(value: str, label: str) -> datetime:
    text = value.replace("/", "-").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(f"{label} 无法解析：{value}")


def _same(left: float, right: float) -> bool:
    return abs(left - right) <= 0.001


def _supplier_from_row(db: Session, row: dict) -> Supplier:
    code = row.get("supplier_code", "")
    name = row.get("supplier_name", "")
    if code:
        found = db.query(Supplier).filter(Supplier.code == code).one_or_none()
        if found:
            if name and found.name != name:
                found.name = name
            return found
    if name:
        found = db.query(Supplier).filter(Supplier.name == name).one_or_none()
        if found:
            return found
    if not code and not name:
        found = db.query(Supplier).filter(Supplier.code == "SUP-UPLOAD").one_or_none()
        if found:
            return found
        code = "SUP-UPLOAD"
        name = "上传导入"
    if not code:
        code = next_numbered_code(db, Supplier, "SUP-UP-")
    supplier = Supplier(code=code, name=name or code, on_time_rate=100, fulfillment_rate=100, lead_time_days=7, last_cooperation_at=now())
    db.add(supplier)
    db.flush()
    return supplier


def _material_from_row(db: Session, code: str, name: str) -> tuple[Material, bool]:
    material = db.query(Material).filter(Material.code == code).one_or_none()
    if material is None:
        material = Material(code=code, name=name or code)
        db.add(material)
        db.flush()
        return material, True
    renamed = bool(name and material.name != name)
    if renamed:
        material.name = name
    return material, renamed


def _apply_inventory(db: Session, row: dict) -> str:
    material, renamed = _material_from_row(db, row["material_code"], row.get("material_name", ""))
    supplier = _supplier_from_row(db, row)
    inv = db.query(Inventory).filter(Inventory.material_id == material.id).one_or_none()
    created = inv is None
    if inv is None:
        moment = now()
        inv = Inventory(
            material_id=material.id,
            supplier_id=supplier.id,
            current_qty=0,
            safety_qty=0,
            daily_consumption=0,
            in_transit_qty=0,
            lead_time_days=supplier.lead_time_days,
            updated_at=moment,
        )
        db.add(inv)
    supplier_changed = False
    if not created and (row.get("supplier_code") or row.get("supplier_name")) and inv.supplier_id != supplier.id:
        inv.supplier_id = supplier.id
        supplier_changed = True
    changed = created or renamed or supplier_changed
    if "current_qty" in row:
        value = _number(row["current_qty"], "当前库存")
        changed = changed or not _same(inv.current_qty, value)
        inv.current_qty = value
    if "safety_qty" in row:
        value = _number(row["safety_qty"], "安全库存")
        changed = changed or not _same(inv.safety_qty, value)
        inv.safety_qty = value
    if "daily_consumption" in row:
        value = _number(row["daily_consumption"], "日均消耗")
        if value < 0:
            raise ValueError("日均消耗不能为负数")
        changed = changed or not _same(inv.daily_consumption, value)
        inv.daily_consumption = value
    if "in_transit_qty" in row:
        value = _number(row["in_transit_qty"], "在途数量")
        changed = changed or not _same(inv.in_transit_qty, value)
        inv.in_transit_qty = value
    if "lead_time_days" in row:
        value = int(_number(row["lead_time_days"], "到货天数"))
        changed = changed or inv.lead_time_days != value
        inv.lead_time_days = value
    if "warehouse" in row:
        changed = changed or inv.warehouse != row["warehouse"]
        inv.warehouse = row["warehouse"]
    if changed:
        inv.updated_at = now()
    if created:
        return "created"
    return "updated" if changed else ""


def _apply_purchase(db: Session, row: dict) -> str:
    order = db.query(PurchaseOrder).filter(PurchaseOrder.code == row["code"]).one_or_none()
    created = order is None
    if order is None:
        material_code = row.get("material_code") or f"MAT-{row['code']}"
        material, _renamed = _material_from_row(db, material_code, row.get("material_name", ""))
        supplier = _supplier_from_row(db, row)
        today = now().date()
        order = PurchaseOrder(
            code=row["code"],
            supplier_id=supplier.id,
            material_id=material.id,
            qty=0,
            delivered_qty=0,
            plan_arrival=today,
            eta_arrival=today,
            amount=0,
            status=row.get("status") or "采购中",
            created_at=now(),
        )
        db.add(order)
    changed = created
    if "status" in row:
        changed = changed or order.status != row["status"]
        order.status = row["status"]
    if "plan_arrival" in row:
        value = _datetime(row["plan_arrival"], "计划到货").date()
        changed = changed or order.plan_arrival != value
        order.plan_arrival = value
    if "eta_arrival" in row:
        value = _datetime(row["eta_arrival"], "预计到货").date()
        changed = changed or order.eta_arrival != value
        order.eta_arrival = value
    if "qty" in row:
        value = _number(row["qty"], "采购数量")
        changed = changed or not _same(order.qty, value)
        order.qty = value
    if "delivered_qty" in row:
        value = _number(row["delivered_qty"], "已交付")
        changed = changed or not _same(order.delivered_qty, value)
        order.delivered_qty = value
    if "amount" in row:
        value = int(_number(row["amount"], "订单金额"))
        changed = changed or order.amount != value
        order.amount = value
    if created:
        return "created"
    return "updated" if changed else ""


def _apply_supplier(db: Session, row: dict) -> str:
    supplier = db.query(Supplier).filter(Supplier.code == row["code"]).one_or_none()
    created = supplier is None
    if supplier is None:
        supplier = Supplier(code=row["code"], name=row.get("name") or row["code"], on_time_rate=100, fulfillment_rate=100, lead_time_days=7, last_cooperation_at=now())
        db.add(supplier)
    changed = created
    if "name" in row:
        changed = changed or supplier.name != row["name"]
        supplier.name = row["name"]
    if "on_time_rate" in row:
        value = _number(row["on_time_rate"], "准时率")
        changed = changed or not _same(supplier.on_time_rate, value)
        supplier.on_time_rate = value
    if "delay_count" in row:
        value = int(_number(row["delay_count"], "历史延期"))
        changed = changed or supplier.delay_count != value
        supplier.delay_count = value
    if "quality_issues" in row:
        value = int(_number(row["quality_issues"], "质量异常"))
        changed = changed or supplier.quality_issues != value
        supplier.quality_issues = value
    if "fulfillment_rate" in row:
        value = _number(row["fulfillment_rate"], "履约率")
        changed = changed or not _same(supplier.fulfillment_rate, value)
        supplier.fulfillment_rate = value
    if "lead_time_days" in row:
        value = int(_number(row["lead_time_days"], "交期"))
        changed = changed or supplier.lead_time_days != value
        supplier.lead_time_days = value
    if created:
        return "created"
    return "updated" if changed else ""


def _apply_logistics(db: Session, row: dict) -> str:
    item = db.query(Logistics).filter(Logistics.code == row["code"]).one_or_none()
    created = item is None
    if item is None:
        material_code = row.get("material_code") or f"MAT-{row['code']}"
        material, _renamed = _material_from_row(db, material_code, row.get("material_name", ""))
        supplier = _supplier_from_row(db, row)
        po_code = row.get("purchase_order_code") or f"PO-{row['code']}"
        order = db.query(PurchaseOrder).filter(PurchaseOrder.code == po_code).one_or_none()
        if order is None:
            today = now().date()
            order = PurchaseOrder(
                code=po_code,
                supplier_id=supplier.id,
                material_id=material.id,
                qty=0,
                delivered_qty=0,
                plan_arrival=today,
                eta_arrival=today,
                amount=0,
                status="运输中",
                created_at=now(),
            )
            db.add(order)
            db.flush()
        moment = now()
        item = Logistics(
            code=row["code"],
            purchase_order_id=order.id,
            supplier_id=supplier.id,
            material_id=material.id,
            current_node=row.get("current_node") or "",
            last_updated_at=_datetime(row["last_updated_at"], "最后更新时间") if row.get("last_updated_at") else moment,
            status=row.get("status") or "运输中",
            shipped_at=_datetime(row["shipped_at"], "发货时间") if row.get("shipped_at") else None,
            eta=_datetime(row["eta"], "预计到达") if row.get("eta") else None,
        )
        db.add(item)
    changed = created
    if "status" in row:
        changed = changed or item.status != row["status"]
        item.status = row["status"]
    if "current_node" in row:
        changed = changed or item.current_node != row["current_node"]
        item.current_node = row["current_node"]
    if "last_updated_at" in row:
        value = _datetime(row["last_updated_at"], "最后更新时间")
        changed = changed or item.last_updated_at != value
        item.last_updated_at = value
    if "shipped_at" in row:
        value = _datetime(row["shipped_at"], "发货时间")
        changed = changed or item.shipped_at != value
        item.shipped_at = value
    if "eta" in row:
        value = _datetime(row["eta"], "预计到达")
        changed = changed or item.eta != value
        item.eta = value
    if created:
        return "created"
    return "updated" if changed else ""


def _apply_price(db: Session, row: dict) -> str:
    material, renamed = _material_from_row(db, row["material_code"], row.get("material_name", ""))
    supplier = _supplier_from_row(db, row)
    price = db.query(PriceRecord).filter(PriceRecord.material_id == material.id).one_or_none()
    created = price is None
    if price is None:
        price = PriceRecord(
            material_id=material.id,
            supplier_id=supplier.id,
            current_price=0,
            previous_price=0,
            updated_at=now(),
            monitored=True,
            history=[],
        )
        db.add(price)
    changed = created or renamed
    if "current_price" in row:
        value = _number(row["current_price"], "当前价格")
        if "previous_price" not in row and not _same(price.current_price, value):
            price.previous_price = price.current_price
            changed = True
        changed = changed or not _same(price.current_price, value)
        price.current_price = value
    if "previous_price" in row:
        value = _number(row["previous_price"], "上次价格")
        changed = changed or not _same(price.previous_price, value)
        price.previous_price = value
    if changed:
        history = list(price.history or [])
        history.append(price.current_price)
        price.history = history[-12:]
        price.monitored = True
        price.updated_at = now()
    if created:
        return "created"
    return "updated" if changed else ""


APPLY = {
    "inventory": _apply_inventory,
    "purchase_orders": _apply_purchase,
    "suppliers": _apply_supplier,
    "logistics": _apply_logistics,
    "prices": _apply_price,
}


def _detect_prices(db: Session, codes: list[str]) -> list[str]:
    rules = load_rules(db)
    created = []
    moment = now()
    for code in codes:
        material = db.query(Material).filter(Material.code == code).one_or_none()
        price = db.query(PriceRecord).filter(PriceRecord.material_id == material.id).one() if material else None
        if price is None or price.risk_level not in ("高风险", "中风险"):
            continue
        if open_alert_exists(db, code, "价格异常"):
            continue
        reason = price_reason(price.current_price, price.previous_price, price.change_ratio, rules)
        supplier = db.get(Supplier, price.supplier_id)
        alert = make_alert(
            db,
            alert_type="价格异常",
            risk_level=price.risk_level,
            object_type="price",
            object_code=code,
            object_name=f"{material.code} {material.name}",
            description=reason,
            discovered_at=moment,
            rule_name="价格上涨阈值",
            rule_detail=reason,
            cause=reason,
            related_supplier_code=supplier.code if supplier else "",
            snapshot={"current_price": price.current_price, "previous_price": price.previous_price, "change_ratio": price.change_ratio},
        )
        created.append(alert.code)
        add_log(db, "规则引擎发现异常", alert.code, "成功", reason, moment)
    return created


def _detect_orders(db: Session, codes: list[str]) -> list[str]:
    created = []
    moment = now()
    for code in codes:
        order = db.query(PurchaseOrder).filter(PurchaseOrder.code == code).one_or_none()
        if order is None or order.status != "延期" or order.risk_level not in ("高风险", "中风险"):
            continue
        if open_alert_exists(db, code, "采购延期"):
            continue
        days = order_delay_days(order.plan_arrival, order.eta_arrival)
        reason = f"计划到货 {order.plan_arrival.isoformat()}，预计到货 {order.eta_arrival.isoformat()}，延期 {days} 天。"
        material = db.get(Material, order.material_id)
        supplier = db.get(Supplier, order.supplier_id)
        alert = make_alert(
            db,
            alert_type="采购延期",
            risk_level=order.risk_level,
            object_type="purchase_order",
            object_code=code,
            object_name=f"{order.code} {material.name if material else ''}".strip(),
            description=reason,
            discovered_at=moment,
            rule_name="采购延期阈值",
            rule_detail=reason,
            cause=reason,
            related_po_code=order.code,
            related_supplier_code=supplier.code if supplier else "",
            snapshot={"status": order.status, "plan_arrival": order.plan_arrival.isoformat(), "eta_arrival": order.eta_arrival.isoformat(), "delay_days": days},
        )
        created.append(alert.code)
        add_log(db, "规则引擎发现异常", alert.code, "成功", reason, moment)
    return created


def _detect_logistics(db: Session, codes: list[str]) -> list[str]:
    rules = load_rules(db)
    created = []
    moment = now()
    for code in codes:
        item = db.query(Logistics).filter(Logistics.code == code).one_or_none()
        if item is None or item.stale_hours < rules["logistics_stall_hours"]:
            continue
        if open_alert_exists(db, code, "物流停滞"):
            continue
        reason = f"物流已 {item.stale_hours:g} 小时没有更新，当前节点 {item.current_node}。"
        material = db.get(Material, item.material_id)
        supplier = db.get(Supplier, item.supplier_id)
        order = db.get(PurchaseOrder, item.purchase_order_id)
        alert = make_alert(
            db,
            alert_type="物流停滞",
            risk_level=item.risk_level,
            object_type="logistics",
            object_code=code,
            object_name=f"{item.code} {material.name if material else ''}".strip(),
            description=reason,
            discovered_at=moment,
            rule_name="物流停滞时间",
            rule_detail=reason,
            cause=reason,
            related_po_code=order.code if order else "",
            related_supplier_code=supplier.code if supplier else "",
            related_logistics_code=item.code,
            snapshot={"status": item.status, "stale_hours": item.stale_hours, "current_node": item.current_node},
        )
        created.append(alert.code)
        add_log(db, "规则引擎发现异常", alert.code, "成功", reason, moment)
    return created


def _detect_suppliers(db: Session, codes: list[str]) -> list[str]:
    created = []
    moment = now()
    for code in codes:
        supplier = db.query(Supplier).filter(Supplier.code == code).one_or_none()
        if supplier is None or supplier.risk_level not in ("高风险", "严重风险"):
            continue
        if open_alert_exists(db, code, "供应商风险"):
            continue
        reason = f"供应商风险评分 {supplier.risk_score:g}，准时率 {supplier.on_time_rate:g}%。"
        alert = make_alert(
            db,
            alert_type="供应商风险",
            risk_level=supplier.risk_level,
            object_type="supplier",
            object_code=code,
            object_name=supplier.name,
            description=reason,
            discovered_at=moment,
            rule_name="供应商风险评分",
            rule_detail=reason,
            cause=reason,
            related_supplier_code=supplier.code,
            snapshot={"risk_score": supplier.risk_score, "on_time_rate": supplier.on_time_rate, "delay_count": supplier.delay_count},
        )
        created.append(alert.code)
        add_log(db, "规则引擎发现异常", alert.code, "成功", reason, moment)
    return created


def _detect(db: Session, data_type: str, codes: list[str]) -> list[str]:
    if not codes:
        return []
    if data_type == "inventory":
        return [item.code for item in detect_inventory_codes(db, codes)]
    if data_type == "prices":
        return _detect_prices(db, codes)
    if data_type == "purchase_orders":
        return _detect_orders(db, codes)
    if data_type == "logistics":
        return _detect_logistics(db, codes)
    return _detect_suppliers(db, codes)


def import_records(db: Session, data_type: str, records: list[dict]) -> dict:
    if data_type not in DATA_TYPES:
        raise ValueError("数据类型只支持库存、采购订单、供应商、物流、价格")
    if not records:
        raise ValueError("没有可导入的数据")
    if len(records) > MAX_ROWS:
        raise ValueError(f"单次最多导入 {MAX_ROWS} 行")
    identity = IDENTITY[data_type]
    changed_codes: list[str] = []
    created = 0
    unchanged = 0
    skipped = []
    for index, raw in enumerate(records, start=1):
        if not isinstance(raw, dict):
            skipped.append({"row": index, "code": "", "reason": "这一行不是对象"})
            continue
        row = normalize_row(data_type, raw)
        code = row.get(identity, "")
        if not code:
            skipped.append({"row": index, "code": "", "reason": "缺少编号"})
            continue
        try:
            status = APPLY[data_type](db, row)
        except (LookupError, ValueError) as exc:
            skipped.append({"row": index, "code": code, "reason": str(exc)})
            continue
        if status in ("created", "updated"):
            if status == "created":
                created += 1
            changed_codes.append(code)
        else:
            unchanged += 1
    if changed_codes:
        db.flush()
        apply_rules(db)
        alerts = _detect(db, data_type, list(dict.fromkeys(changed_codes)))
    else:
        alerts = []
    moment = now()
    updated = len(changed_codes) - created
    summary = f"{DATA_TYPES[data_type]} 接收 {len(records)} 行，新增 {created} 行，更新 {updated} 行，未变化 {unchanged} 行，新增异常 {len(alerts)} 条"
    if skipped:
        summary += f"，跳过 {len(skipped)} 行"
    add_log(db, "上传业务数据", data_type, "成功" if not skipped else "部分成功", summary, moment)
    return {
        "data_type": data_type,
        "received": len(records),
        "created": created,
        "updated": updated,
        "unchanged": unchanged,
        "skipped": skipped[:30],
        "skipped_count": len(skipped),
        "alerts": alerts,
        "message": summary,
    }
