from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import one_or_404, paging
from app.core.config import settings
from app.core.database import get_db
from app.models import Alert, WorkOrder, WorkOrderLog
from app.schemas.dto import WorkOrderAction, WorkOrderCreate
from app.services.alert_engine import default_due, ensure_inventory_alert, next_numbered_code
from app.services.constants import DEPT_OWNER
from app.services.kpi import work_order_summary
from app.services.present import apply_sort, fmt_dt, page_payload
from app.services.settings_store import add_log, now

router = APIRouter(prefix="/api/work-orders", tags=["work-orders"])


def _item(row: WorkOrder) -> dict:
    return {
        "id": row.id,
        "code": row.code,
        "alert_id": row.alert_id,
        "alert_code": row.alert.code if row.alert else "",
        "risk_level": row.risk_level,
        "alert_type": row.alert_type,
        "department": row.department,
        "owner": row.owner,
        "created_at": fmt_dt(row.created_at),
        "due_at": fmt_dt(row.due_at),
        "closed_at": fmt_dt(row.closed_at),
        "status": row.status,
        "progress": row.progress,
        "opinion": row.opinion,
        "handling_minutes": row.handling_minutes,
    }


def _write_log(db: Session, row: WorkOrder, action: str, content: str) -> None:
    moment = now()
    db.add(WorkOrderLog(work_order_id=row.id, action=action, operator=row.owner or "供应链负责人", content=content, created_at=moment))


@router.get("")
def work_order_list(params: dict = Depends(paging), status: str = "", risk_level: str = "", db: Session = Depends(get_db)):
    query = db.query(WorkOrder)
    if status:
        query = query.filter(WorkOrder.status == status)
    if risk_level:
        query = query.filter(WorkOrder.risk_level == risk_level)
    if params["keyword"]:
        word = f"%{params['keyword']}%"
        query = query.outerjoin(Alert, WorkOrder.alert_id == Alert.id).filter(
            or_(WorkOrder.code.like(word), WorkOrder.owner.like(word), WorkOrder.department.like(word), Alert.code.like(word))
        )
    query = apply_sort(query, WorkOrder, params["sort_by"], params["sort_order"], {"created_at", "due_at", "status", "progress"}, "created_at")
    total = query.order_by(None).count()
    rows = query.offset((params["page"] - 1) * params["page_size"]).limit(params["page_size"]).all()
    return page_payload([_item(row) for row in rows], total, params["page"], params["page_size"], work_order_summary(db))


@router.post("")
def create_work_order(body: WorkOrderCreate, db: Session = Depends(get_db)):
    alert = None
    if body.alert_id:
        alert = db.get(Alert, body.alert_id)
        if alert is None:
            raise HTTPException(status_code=404, detail="关联异常不存在")
    elif body.object_type == "inventory" and body.object_code:
        alert = ensure_inventory_alert(db, body.object_code)
        if alert is None:
            raise HTTPException(status_code=400, detail="该物料当前没有可建单的风险")
    else:
        raise HTTPException(status_code=400, detail="请提供异常或库存对象")
    moment = now()
    department = body.department
    owner = body.owner
    if department == "供应链管理部":
        department, owner = DEPT_OWNER.get(alert.alert_type, (department, owner))
    row = WorkOrder(
        code=next_numbered_code(db, WorkOrder, f"WO-{moment.strftime('%Y%m%d')}-"),
        alert_id=alert.id,
        risk_level=alert.risk_level,
        alert_type=alert.alert_type,
        department=department,
        owner=owner,
        created_at=moment,
        due_at=default_due(moment, body.due_hours),
        status="待处理",
        progress=0,
        opinion=body.opinion,
        attachments=[],
    )
    db.add(row)
    db.flush()
    _write_log(db, row, "创建工单", body.opinion or f"由异常 {alert.code} 创建")
    add_log(db, "创建处置工单", alert.code, "成功", row.code, moment)
    db.commit()
    db.refresh(row)
    return _item(row)


@router.get("/{key}")
def work_order_detail(key: str, db: Session = Depends(get_db)):
    row = one_or_404(db, WorkOrder, key)
    logs = db.query(WorkOrderLog).filter(WorkOrderLog.work_order_id == row.id).order_by(WorkOrderLog.created_at.asc()).all()
    alert = row.alert
    return {
        "work_order": _item(row),
        "attachments": row.attachments or [],
        "alert": None
        if alert is None
        else {"id": alert.id, "code": alert.code, "risk_level": alert.risk_level, "alert_type": alert.alert_type, "description": alert.description, "ai_status": alert.ai_status, "object_name": alert.object_name},
        "logs": [{"id": item.id, "action": item.action, "operator": item.operator, "content": item.content, "created_at": fmt_dt(item.created_at)} for item in logs],
    }


@router.post("/{key}/action")
def work_order_action(key: str, body: WorkOrderAction, db: Session = Depends(get_db)):
    row = one_or_404(db, WorkOrder, key)
    action = body.action
    if row.status == "已完成":
        raise HTTPException(status_code=400, detail="工单已关闭")
    moment = now()
    if action == "start":
        if row.status != "待处理":
            raise HTTPException(status_code=400, detail="只有待处理工单可以开始处理")
        row.status = "处理中"
        row.progress = max(row.progress, 30)
        message = "开始处理"
    elif action == "submit":
        if row.status != "处理中":
            raise HTTPException(status_code=400, detail="请先开始处理，再提交结果")
        row.status = "待确认"
        row.progress = max(row.progress, 80)
        row.opinion = body.opinion or row.opinion
        message = body.opinion or "提交处理结果"
    elif action == "delay":
        if row.status not in ("待处理", "处理中"):
            raise HTTPException(status_code=400, detail="当前状态不能申请延期")
        row.due_at = default_due(row.due_at, body.delay_hours)
        message = body.opinion or f"申请延期 {body.delay_hours} 小时"
    elif action == "close":
        row.status = "已完成"
        row.progress = 100
        row.closed_at = moment
        row.handling_minutes = max(1, int((moment - row.created_at).total_seconds() // 60))
        row.opinion = body.opinion or row.opinion
        message = body.opinion or "关闭工单"
        if row.alert and row.alert.status != "已处理":
            still_open = db.query(WorkOrder).filter(WorkOrder.alert_id == row.alert_id, WorkOrder.id != row.id, WorkOrder.status != "已完成").count()
            if still_open == 0:
                row.alert.status = "已处理"
    else:
        raise HTTPException(status_code=400, detail="不支持的操作")
    _write_log(db, row, action, message)
    add_log(db, "更新处置工单", row.code, "成功", message, moment)
    db.commit()
    return _item(row)


@router.post("/{key}/attachments")
async def upload_attachment(key: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    row = one_or_404(db, WorkOrder, key)
    filename = Path(file.filename or "").name
    if not filename or filename in {".", ".."}:
        raise HTTPException(status_code=400, detail="文件名无效")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="文件是空的")
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="附件不能超过 10MB")
    folder = settings.runtime_path / "uploads" / row.code
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / filename
    try:
        target.write_bytes(content)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"附件保存失败：{exc}") from exc
    files = list(row.attachments or [])
    files.append({"name": filename, "size": len(content), "uploaded_at": fmt_dt(now())})
    row.attachments = files
    _write_log(db, row, "上传附件", filename)
    add_log(db, "上传工单附件", row.code, "成功", filename)
    db.commit()
    return {"attachments": row.attachments}
