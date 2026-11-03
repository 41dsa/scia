from datetime import datetime

from sqlalchemy.orm import Session

from app.models import OperationLog, RiskRule, SystemSetting


def now() -> datetime:
    return datetime.now().replace(microsecond=0)


def get_setting(db: Session, key: str, default: str | None = None) -> str | None:
    row = db.query(SystemSetting).filter(SystemSetting.key == key).one_or_none()
    if row is None:
        return default
    return row.value


def set_setting(db: Session, key: str, value: str) -> None:
    row = db.query(SystemSetting).filter(SystemSetting.key == key).one_or_none()
    if row is None:
        db.add(SystemSetting(key=key, value=value))
    else:
        row.value = value


def delete_setting(db: Session, key: str) -> None:
    db.query(SystemSetting).filter(SystemSetting.key == key).delete(synchronize_session=False)


def load_rules(db: Session) -> dict[str, float]:
    rows = db.query(RiskRule).all()
    return {row.key: float(row.value) for row in rows}


def add_log(
    db: Session,
    action: str,
    object_code: str = "",
    result: str = "成功",
    detail: str = "",
    created_at: datetime | None = None,
) -> None:
    username = get_setting(db, "user_name") or "供应链负责人"
    db.add(
        OperationLog(
            username=username,
            action=action,
            object_code=object_code,
            result=result,
            detail=detail,
            created_at=created_at or now(),
        )
    )
