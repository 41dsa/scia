import csv
import json
import shutil
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import Inventory, Logistics, Material, PurchaseOrder, RpaFile, RpaRun, RpaTask, Supplier
from app.services.alert_engine import detect_inventory_codes, next_numbered_code
from app.services.constants import ROBOTS
from app.services.rules import apply_rules
from app.services.settings_store import add_log, get_setting, now

RUNTIME_DIRS = [
    "trigger",
    "running",
    "result/done",
    "data/inventory",
    "data/purchase_orders",
    "data/suppliers",
    "data/logistics",
    "logs",
    "uploads",
]


def ensure_runtime() -> Path:
    root = settings.runtime_path
    for relative in RUNTIME_DIRS:
        (root / relative).mkdir(parents=True, exist_ok=True)
    return root


def mock_rpa_enabled(db: Session) -> bool:
    override = get_setting(db, "mock_rpa_override")
    if override in ("true", "false"):
        return override == "true"
    return settings.mock_rpa


def append_step(task: RpaTask, text: str) -> None:
    steps = list(task.step_logs or [])
    steps.append({"time": now().strftime("%Y-%m-%d %H:%M:%S"), "message": text})
    task.step_logs = steps


def write_trigger(task: RpaTask) -> Path:
    root = ensure_runtime()
    payload = {
        "task_id": task.code,
        "task_type": task.task_type,
        "robot_name": task.robot_name,
        "priority": task.priority,
        "created_at": task.created_at.strftime("%Y-%m-%d %H:%M:%S"),
        "output": task.output_file,
    }
    path = root / "trigger" / f"{task.code}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def create_task(db: Session, task_type: str, trigger_mode: str = "手动", priority: str = "HIGH", name: str | None = None) -> RpaTask:
    if task_type not in ROBOTS:
        raise ValueError("不支持的任务类型")
    if trigger_mode not in ("手动", "定时", "文件触发"):
        raise ValueError("触发方式只支持手动、定时、文件触发")
    robot_name, default_name = ROBOTS[task_type]
    moment = now()
    code = next_numbered_code(db, RpaTask, f"TASK-{moment.strftime('%Y%m%d')}-")
    output = f"{task_type.lower()}_{moment.strftime('%Y%m%d%H%M%S')}.csv"
    task = RpaTask(
        code=code,
        name=name or default_name,
        robot_name=robot_name,
        task_type=task_type,
        trigger_mode=trigger_mode,
        status="待执行",
        priority=priority,
        output_file=output,
        created_at=moment,
        step_logs=[],
        result_imported=False,
        message="已生成触发文件",
    )
    db.add(task)
    db.flush()
    path = write_trigger(task)
    append_step(task, f"已写入触发文件 {path.name}")
    add_log(db, "创建RPA任务", task.code, "成功", task.name, moment)
    db.flush()
    return task


def begin_mock(db: Session, task: RpaTask) -> None:
    if task.status not in ("待执行", "异常"):
        raise ValueError("只有待执行或异常任务可以模拟执行")
    if not mock_rpa_enabled(db):
        raise ValueError("MOCK_RPA 已关闭。请让影刀监听 trigger 目录，并把结果 JSON 写入 result。")
    root = ensure_runtime()
    trigger = root / "trigger" / f"{task.code}.json"
    if not trigger.exists():
        write_trigger(task)
        trigger = root / "trigger" / f"{task.code}.json"
    running = root / "running" / trigger.name
    if running.exists():
        running.unlink()
    shutil.move(str(trigger), str(running))
    task.status = "执行中"
    task.started_at = now()
    task.message = "模拟执行中"
    append_step(task, "数字员工开始执行")
    db.add(RpaRun(task_id=task.id, status="执行中", started_at=task.started_at, log="模拟执行开始"))
    db.flush()


def _inventory_csv(db: Session, path: Path) -> tuple[int, list[str]]:
    rows = (
        db.query(Inventory, Material, Supplier)
        .join(Material, Inventory.material_id == Material.id)
        .join(Supplier, Inventory.supplier_id == Supplier.id)
        .order_by(Inventory.id.asc())
        .all()
    )
    target_codes: list[str] = []
    chosen = None
    for inv, material, _supplier in reversed(rows):
        if inv.risk_level == "正常" and inv.available_days >= 14 and inv.daily_consumption > 0:
            chosen = material.code
            break
    if chosen is None:
        raise RuntimeError("没有可用于制造新异常的健康物料")
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            ["material_code", "warehouse", "current_qty", "safety_qty", "daily_consumption", "in_transit_qty", "lead_time_days", "supplier_code"]
        )
        for inv, material, supplier in rows:
            current = inv.current_qty
            if material.code == chosen:
                current = max(1, round(inv.daily_consumption, 2))
                target_codes.append(material.code)
            writer.writerow(
                [
                    material.code,
                    inv.warehouse,
                    current,
                    inv.safety_qty,
                    inv.daily_consumption,
                    inv.in_transit_qty,
                    inv.lead_time_days,
                    supplier.code,
                ]
            )
    return len(rows), target_codes


def _plain_csv(path: Path, header: list[str], data_rows: list[list]) -> int:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(data_rows)
    return len(data_rows)


def build_mock_files(db: Session, task: RpaTask) -> tuple[Path, list[str]]:
    root = ensure_runtime()
    folder = {
        "COLLECT_INVENTORY": "inventory",
        "COLLECT_PURCHASE_ORDERS": "purchase_orders",
        "COLLECT_SUPPLIERS": "suppliers",
        "COLLECT_LOGISTICS": "logistics",
    }[task.task_type]
    csv_path = root / "data" / folder / task.output_file
    changed: list[str] = []
    if task.task_type == "COLLECT_INVENTORY":
        count, changed = _inventory_csv(db, csv_path)
    elif task.task_type == "COLLECT_PURCHASE_ORDERS":
        rows = db.query(PurchaseOrder).filter(PurchaseOrder.status == "延期").all()
        count = _plain_csv(csv_path, ["code", "status", "plan_arrival", "eta_arrival"], [[r.code, r.status, r.plan_arrival.isoformat(), r.eta_arrival.isoformat()] for r in rows])
    elif task.task_type == "COLLECT_SUPPLIERS":
        rows = db.query(Supplier).all()
        count = _plain_csv(csv_path, ["code", "name", "on_time_rate", "risk_level"], [[r.code, r.name, r.on_time_rate, r.risk_level] for r in rows])
    else:
        rows = db.query(Logistics).filter(Logistics.status == "异常").all()
        count = _plain_csv(csv_path, ["code", "status", "stale_hours", "current_node"], [[r.code, r.status, r.stale_hours, r.current_node] for r in rows])
    relative = f"data/{folder}/{task.output_file}"
    result = {
        "task_id": task.code,
        "status": "SUCCESS",
        "started_at": (task.started_at or now()).strftime("%Y-%m-%d %H:%M:%S"),
        "finished_at": now().strftime("%Y-%m-%d %H:%M:%S"),
        "changed_material_codes": changed,
        "files": [{"type": folder, "path": relative, "records": count}],
    }
    result_path = root / "result" / f"{task.code}.json"
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result_path, changed


def _inside(root: Path, path: Path) -> Path:
    resolved = path.resolve()
    if root.resolve() not in resolved.parents and resolved != root.resolve():
        raise ValueError("结果文件路径超出运行目录")
    return resolved


def import_inventory_csv(db: Session, csv_path: Path, only_codes: list[str] | None = None) -> list[str]:
    if not csv_path.exists():
        raise FileNotFoundError(f"文件不存在：{csv_path.name}")
    changed: list[str] = []
    try:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames or "material_code" not in reader.fieldnames or "current_qty" not in reader.fieldnames:
                raise ValueError("CSV 缺少 material_code 或 current_qty 列")
            for line_no, row in enumerate(reader, start=2):
                code = (row.get("material_code") or "").strip()
                if not code:
                    raise ValueError(f"第 {line_no} 行缺少物料编号")
                if only_codes is not None and code not in only_codes:
                    continue
                material = db.query(Material).filter(Material.code == code).one_or_none()
                if material is None:
                    raise ValueError(f"找不到物料 {code}")
                inv = db.query(Inventory).filter(Inventory.material_id == material.id).one()
                try:
                    new_qty = float(row["current_qty"])
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"{code} 的库存数量无法解析") from exc
                if abs(new_qty - inv.current_qty) > 0.001:
                    changed.append(code)
                inv.current_qty = new_qty
                if row.get("safety_qty"):
                    inv.safety_qty = float(row["safety_qty"])
                if row.get("daily_consumption"):
                    inv.daily_consumption = float(row["daily_consumption"])
                if row.get("in_transit_qty"):
                    inv.in_transit_qty = float(row["in_transit_qty"])
                if row.get("lead_time_days"):
                    inv.lead_time_days = int(float(row["lead_time_days"]))
                if row.get("warehouse"):
                    inv.warehouse = row["warehouse"]
                inv.updated_at = now()
    except UnicodeError as exc:
        raise ValueError("CSV 编码无法解析，请使用 UTF-8") from exc
    return changed


def ingest_result_file(db: Session, result_path: Path) -> RpaTask | None:
    root = ensure_runtime()
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    code = payload.get("task_id")
    task = db.query(RpaTask).filter(RpaTask.code == code).one_or_none()
    if task is None:
        raise ValueError(f"找不到任务 {code}")
    if task.result_imported:
        done = root / "result" / "done" / result_path.name
        if result_path.exists() and result_path.resolve() != done.resolve():
            done.parent.mkdir(parents=True, exist_ok=True)
            if done.exists():
                done.unlink()
            shutil.move(str(result_path), str(done))
        return task
    files = payload.get("files") or []
    if not files:
        raise ValueError("结果 JSON 没有 files")
    changed = payload.get("changed_material_codes") or []
    for item in files:
        relative = item.get("path") or ""
        file_path = _inside(root, root / relative)
        file_type = item.get("type") or ""
        records = int(item.get("records") or 0)
        if file_type == "inventory":
            detected_changes = import_inventory_csv(db, file_path, only_codes=changed or None)
            if not changed:
                changed = detected_changes
            records = records or sum(1 for _ in file_path.open(encoding="utf-8-sig")) - 1
        elif not file_path.exists():
            raise FileNotFoundError(f"文件不存在：{relative}")
        db.add(RpaFile(task_id=task.id, file_type=file_type, path=relative, records=records))
    apply_rules(db)
    new_alerts = detect_inventory_codes(db, changed) if changed else []
    finished = now()
    task.status = "成功"
    task.finished_at = finished
    if task.started_at:
        task.duration_sec = max(1, int((finished - task.started_at).total_seconds()))
    task.result = "成功"
    task.result_imported = True
    task.message = f"已导入数据，新发现异常 {len(new_alerts)} 条"
    append_step(task, "读取 result JSON")
    append_step(task, "导入业务数据")
    append_step(task, f"异常检测完成，新增 {len(new_alerts)} 条")
    run = db.query(RpaRun).filter(RpaRun.task_id == task.id).order_by(RpaRun.id.desc()).first()
    if run:
        run.status = "成功"
        run.finished_at = finished
        run.log = task.message
    done = root / "result" / "done" / result_path.name
    done.parent.mkdir(parents=True, exist_ok=True)
    if done.exists():
        done.unlink()
    if result_path.exists():
        shutil.move(str(result_path), str(done))
    running = root / "running" / f"{task.code}.json"
    if running.exists():
        running.unlink()
    add_log(db, "导入RPA结果", task.code, "成功", task.message, finished)
    db.flush()
    return task


def finish_mock(db: Session, task_id: int) -> RpaTask:
    task = db.get(RpaTask, task_id)
    if task is None:
        raise ValueError("任务不存在")
    try:
        append_step(task, "生成 CSV")
        result_path, _changed = build_mock_files(db, task)
        append_step(task, "写入 result JSON")
        ingest_result_file(db, result_path)
    except Exception as exc:
        task.status = "异常"
        task.finished_at = now()
        task.result = "失败"
        task.message = str(exc)
        append_step(task, f"执行失败：{exc}")
        add_log(db, "模拟执行RPA", task.code, "失败", str(exc), task.finished_at)
        db.flush()
        raise
    return task


def scan_results() -> None:
    root = ensure_runtime()
    result_dir = root / "result"
    if not result_dir.exists():
        return
    db = SessionLocal()
    try:
        for path in sorted(result_dir.glob("*.json")):
            try:
                ingest_result_file(db, path)
                db.commit()
            except Exception as exc:
                db.rollback()
                log_path = root / "logs" / "watcher.log"
                with log_path.open("a", encoding="utf-8") as handle:
                    handle.write(f"{datetime.now().isoformat()} {path.name} {exc}\n")
    finally:
        db.close()


def robot_board(db: Session) -> list[dict]:
    robots = []
    for task_type, (name, title) in ROBOTS.items():
        latest = db.query(RpaTask).filter(RpaTask.robot_name == name).order_by(RpaTask.id.desc()).first()
        if latest and latest.status == "执行中":
            status = "执行中"
        elif latest and latest.status == "异常":
            status = "异常"
        elif latest and latest.status == "成功":
            status = "在线"
        else:
            status = "空闲"
        robots.append({"name": name, "status": status, "task_type": task_type, "duty": title})
    return robots
