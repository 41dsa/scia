from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import paging
from app.core.config import settings
from app.core.database import get_db
from app.models import OperationLog, RiskRule
from app.schemas.dto import RulePut, SystemPut
from app.services.alert_engine import sync_open_alert_levels
from app.services.present import fmt_dt, page_payload
from app.services.rpa_service import ensure_runtime, mock_rpa_enabled
from app.services.rules import apply_rules, validate_rule_values
from app.services.settings_store import add_log, delete_setting, get_setting, set_setting

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings/rules")
def get_rules(db: Session = Depends(get_db)):
    rows = db.query(RiskRule).order_by(RiskRule.id.asc()).all()
    return {
        "rules": [
            {"key": row.key, "name": row.name, "value": row.value, "unit": row.unit, "description": row.description, "group": row.group_name}
            for row in rows
        ]
    }


@router.put("/settings/rules")
def put_rules(body: RulePut, db: Session = Depends(get_db)):
    current = {row.key: row for row in db.query(RiskRule).all()}
    unknown = [key for key in body.rules if key not in current]
    if unknown:
        raise HTTPException(status_code=400, detail="未知规则：" + "、".join(unknown))
    merged = {key: row.value for key, row in current.items()}
    merged.update(body.rules)
    try:
        validate_rule_values(merged)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    for key, value in body.rules.items():
        current[key].value = value
    try:
        apply_rules(db)
        changed = sync_open_alert_levels(db)
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"规则重算失败：{exc}") from exc
    add_log(db, "更新风险规则", "RULES", "成功", f"重算未关闭异常 {changed} 条")
    db.commit()
    return {"ok": True, "updated_alerts": changed}


@router.post("/settings/recalculate")
def recalculate(db: Session = Depends(get_db)):
    try:
        apply_rules(db)
        changed = sync_open_alert_levels(db)
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"规则重算失败：{exc}") from exc
    add_log(db, "重算风险等级", "RULES", "成功", f"更新未关闭异常 {changed} 条")
    db.commit()
    return {"ok": True, "updated_alerts": changed}


@router.get("/settings/system")
def system_view(db: Session = Depends(get_db)):
    runtime = ensure_runtime()
    override = get_setting(db, "mock_rpa_override")
    return {
        "company": get_setting(db, "company", "星澜智造"),
        "user_name": get_setting(db, "user_name", "供应链负责人"),
        "user_title": get_setting(db, "user_title", "供应链负责人"),
        "data_date": get_setting(db, "data_date"),
        "last_updated": get_setting(db, "last_updated"),
        "monitor_status": get_setting(db, "monitor_status", "监控正常"),
        "mock_rpa": mock_rpa_enabled(db),
        "mock_rpa_source": "database" if override in ("true", "false") else "env",
        "ai_provider": settings.ai_provider,
        "dify_configured": settings.dify_configured,
        "dify_base_url": settings.dify_base_url,
        "runtime_dir": str(runtime),
        "directories": {
            "trigger": str(runtime / "trigger"),
            "running": str(runtime / "running"),
            "result": str(runtime / "result"),
            "data": str(runtime / "data"),
            "logs": str(runtime / "logs"),
        },
    }


@router.put("/settings/system")
def system_update(body: SystemPut, db: Session = Depends(get_db)):
    if body.company is not None:
        name = body.company.strip()
        if not name:
            raise HTTPException(status_code=400, detail="企业名称不能为空")
        set_setting(db, "company", name)
    if body.clear_mock_override:
        delete_setting(db, "mock_rpa_override")
    elif body.mock_rpa is not None:
        set_setting(db, "mock_rpa_override", "true" if body.mock_rpa else "false")
    add_log(db, "更新系统设置", "SETTINGS", "成功", "")
    db.commit()
    return system_view(db)


@router.get("/operation-logs")
def logs(params: dict = Depends(paging), db: Session = Depends(get_db)):
    query = db.query(OperationLog)
    if params["keyword"]:
        word = f"%{params['keyword']}%"
        query = query.filter((OperationLog.action.like(word)) | (OperationLog.object_code.like(word)) | (OperationLog.username.like(word)))
    query = query.order_by(OperationLog.created_at.desc(), OperationLog.id.desc())
    total = query.order_by(None).count()
    rows = query.offset((params["page"] - 1) * params["page_size"]).limit(params["page_size"]).all()
    items = [
        {"id": row.id, "username": row.username, "action": row.action, "object_code": row.object_code, "result": row.result, "detail": row.detail, "created_at": fmt_dt(row.created_at)}
        for row in rows
    ]
    return page_payload(items, total, params["page"], params["page_size"])


@router.get("/system/meta")
def meta(db: Session = Depends(get_db)):
    return {
        "data_date": get_setting(db, "data_date", "2026-11-02"),
        "last_updated": get_setting(db, "last_updated"),
        "monitor_status": get_setting(db, "monitor_status", "监控正常"),
        "user_name": get_setting(db, "user_name", "供应链负责人"),
        "user_title": get_setting(db, "user_title", "供应链负责人"),
        "company": get_setting(db, "company", "星澜智造"),
    }


@router.post("/system/refresh")
def refresh(db: Session = Depends(get_db)):
    from app.services.settings_store import now

    set_setting(db, "last_updated", now().strftime("%Y-%m-%d %H:%M:%S"))
    add_log(db, "刷新数据", "SCIA", "成功", "重新加载监控快照")
    db.commit()
    return meta(db)


@router.post("/system/reseed")
def reseed(db: Session = Depends(get_db)):
    from app.services.mock_data_service import seed

    try:
        seed(db, force=True)
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"重新生成演示数据失败：{exc}") from exc
    return {"ok": True, "message": "演示数据已重新生成"}
