from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import one_or_404, paging
from app.core.database import get_db
from app.models import RpaFile, RpaTask
from app.schemas.dto import RpaTaskCreate
from app.services.kpi import rpa_today_count
from app.services.present import apply_sort, fmt_dt, page_payload
from app.services.rpa_service import begin_mock, create_task, finish_mock, mock_rpa_enabled, robot_board

router = APIRouter(prefix="/api/rpa", tags=["rpa"])


def _item(row: RpaTask) -> dict:
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "robot_name": row.robot_name,
        "task_type": row.task_type,
        "trigger_mode": row.trigger_mode,
        "status": row.status,
        "priority": row.priority,
        "started_at": fmt_dt(row.started_at),
        "finished_at": fmt_dt(row.finished_at),
        "duration_sec": row.duration_sec,
        "result": row.result,
        "message": row.message,
        "created_at": fmt_dt(row.created_at),
        "output_file": row.output_file,
    }


@router.get("/tasks")
def tasks(params: dict = Depends(paging), status: str = "", task_type: str = "", db: Session = Depends(get_db)):
    query = db.query(RpaTask)
    if status:
        query = query.filter(RpaTask.status == status)
    if task_type:
        query = query.filter(RpaTask.task_type == task_type)
    if params["keyword"]:
        word = f"%{params['keyword']}%"
        query = query.filter(or_(RpaTask.code.like(word), RpaTask.name.like(word), RpaTask.robot_name.like(word)))
    query = apply_sort(query, RpaTask, params["sort_by"], params["sort_order"], {"created_at", "status", "duration_sec"}, "created_at")
    total = query.order_by(None).count()
    rows = query.offset((params["page"] - 1) * params["page_size"]).limit(params["page_size"]).all()
    summary = {
        "today": rpa_today_count(db),
        "success": db.query(RpaTask).filter(RpaTask.status == "成功").count(),
        "running": db.query(RpaTask).filter(RpaTask.status == "执行中").count(),
        "failed": db.query(RpaTask).filter(RpaTask.status == "异常").count(),
        "mock_rpa": mock_rpa_enabled(db),
    }
    return {**page_payload([_item(row) for row in rows], total, params["page"], params["page_size"], summary), "robots": robot_board(db)}


@router.post("/tasks")
def create(body: RpaTaskCreate, db: Session = Depends(get_db)):
    try:
        row = create_task(db, body.task_type, body.trigger_mode, body.priority, body.name)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.refresh(row)
    return _item(row)


@router.get("/tasks/{key}")
def detail(key: str, db: Session = Depends(get_db)):
    row = one_or_404(db, RpaTask, key)
    files = db.query(RpaFile).filter(RpaFile.task_id == row.id).all()
    return {"task": _item(row), "steps": row.step_logs or [], "files": [{"type": item.file_type, "path": item.path, "records": item.records} for item in files]}


@router.post("/tasks/{key}/mock-run")
async def mock_run(key: str, db: Session = Depends(get_db)):
    row = one_or_404(db, RpaTask, key)
    try:
        begin_mock(db, row)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    import asyncio

    await asyncio.sleep(3)
    try:
        finish_mock(db, row.id)
        db.commit()
    except Exception as exc:
        if row.status == "异常":
            db.commit()
        else:
            db.rollback()
        raise HTTPException(status_code=500, detail=f"模拟执行失败：{exc}") from exc
    db.refresh(row)
    files = db.query(RpaFile).filter(RpaFile.task_id == row.id).all()
    return {"task": _item(row), "steps": row.step_logs or [], "files": [{"type": item.file_type, "path": item.path, "records": item.records} for item in files]}
