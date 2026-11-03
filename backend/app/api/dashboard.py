from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Alert
from app.services.kpi import dashboard_overview
from app.services.present import fmt_dt

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/overview")
def overview(db: Session = Depends(get_db)):
    payload = dashboard_overview(db)
    events = (
        db.query(Alert)
        .filter(Alert.risk_level == "高风险")
        .order_by(Alert.discovered_at.desc())
        .limit(8)
        .all()
    )
    payload["high_risk_events"] = [
        {
            "id": item.id,
            "code": item.code,
            "risk_level": item.risk_level,
            "alert_type": item.alert_type,
            "object_name": item.object_name,
            "description": item.description,
            "discovered_at": fmt_dt(item.discovered_at),
            "status": item.status,
        }
        for item in events
    ]
    return payload
