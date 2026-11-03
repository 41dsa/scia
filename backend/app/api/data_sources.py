from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import one_or_404, paging
from app.core.database import get_db
from app.models import DataSource
from app.services.present import apply_sort, fmt_dt, page_payload
from app.services.settings_store import add_log, now

router = APIRouter(prefix="/api/data-sources", tags=["data-sources"])


def _item(row: DataSource) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "source_type": row.source_type,
        "status": row.status,
        "last_sync_at": fmt_dt(row.last_sync_at),
        "frequency": row.frequency,
        "record_count": row.record_count,
        "owner": row.owner,
    }


@router.get("")
def sources(params: dict = Depends(paging), source_type: str = "", db: Session = Depends(get_db)):
    query = db.query(DataSource)
    if source_type:
        query = query.filter(DataSource.source_type == source_type)
    if params["keyword"]:
        word = f"%{params['keyword']}%"
        query = query.filter(or_(DataSource.name.like(word), DataSource.owner.like(word), DataSource.source_type.like(word)))
    query = apply_sort(query, DataSource, params["sort_by"], params["sort_order"], {"last_sync_at", "name", "record_count"}, "last_sync_at")
    total = query.order_by(None).count()
    rows = query.offset((params["page"] - 1) * params["page_size"]).limit(params["page_size"]).all()
    normal = db.query(DataSource).filter(DataSource.status == "正常").count()
    return page_payload([_item(row) for row in rows], total, params["page"], params["page_size"], {"total": db.query(DataSource).count(), "normal": normal})


@router.get("/{key}")
def detail(key: str, db: Session = Depends(get_db)):
    row = one_or_404(db, DataSource, key, code_field="name")
    if str(key).isdigit():
        row = db.get(DataSource, int(key)) or row
    return {
        "source": {
            **_item(row),
            "description": row.description,
            "sync_mode": row.sync_mode,
            "error_log": row.error_log or "暂无错误",
        },
        "sync_logs": row.sync_logs or [],
    }


def _touch(db: Session, row: DataSource, action: str) -> dict:
    moment = now()
    row.last_sync_at = moment
    row.status = "正常"
    logs = list(row.sync_logs or [])
    logs.append({"time": fmt_dt(moment), "result": "成功", "message": action})
    row.sync_logs = logs[-8:]
    add_log(db, action, row.name, "成功", f"{row.record_count} 条", moment)
    db.commit()
    return {"ok": True, "message": f"{action}成功（Mock）", "last_sync_at": fmt_dt(moment)}


@router.post("/{source_id}/sync")
def sync_source(source_id: int, db: Session = Depends(get_db)):
    row = db.get(DataSource, source_id)
    if row is None:
        raise HTTPException(status_code=404, detail="数据源不存在")
    return _touch(db, row, "立即同步")


@router.post("/{source_id}/test")
def test_source(source_id: int, db: Session = Depends(get_db)):
    row = db.get(DataSource, source_id)
    if row is None:
        raise HTTPException(status_code=404, detail="数据源不存在")
    add_log(db, "测试数据源连接", row.name, "成功", "Mock 连接")
    db.commit()
    return {"ok": True, "latency_ms": 36, "message": "连接成功（Mock）"}
