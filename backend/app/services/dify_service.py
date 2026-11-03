import json
from datetime import datetime

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Alert, AlertAnalysis, Inventory, Logistics, Material, PriceRecord, PurchaseOrder, Supplier
from app.schemas.dto import AIResult
from app.services.constants import LEVEL_CODE
from app.services.settings_store import add_log, now


def build_context(db: Session, alert: Alert) -> dict:
    context = {
        "alert_code": alert.code,
        "alert_type": alert.alert_type,
        "risk_level": alert.risk_level,
        "object_type": alert.object_type,
        "object_code": alert.object_code,
        "object_name": alert.object_name,
        "description": alert.description,
        "rule": alert.rule_detail,
        "snapshot": alert.snapshot or {},
    }
    if alert.related_supplier_code:
        supplier = db.query(Supplier).filter(Supplier.code == alert.related_supplier_code).one_or_none()
        if supplier:
            context["supplier"] = {
                "code": supplier.code,
                "name": supplier.name,
                "on_time_rate": supplier.on_time_rate,
                "delay_count": supplier.delay_count,
                "quality_issues": supplier.quality_issues,
                "risk_score": supplier.risk_score,
                "risk_level": supplier.risk_level,
            }
    if alert.related_po_code:
        order = db.query(PurchaseOrder).filter(PurchaseOrder.code == alert.related_po_code).one_or_none()
        if order:
            context["purchase_order"] = {
                "code": order.code,
                "status": order.status,
                "plan_arrival": order.plan_arrival.isoformat(),
                "eta_arrival": order.eta_arrival.isoformat(),
                "qty": order.qty,
                "delivered_qty": order.delivered_qty,
            }
    if alert.related_logistics_code:
        item = db.query(Logistics).filter(Logistics.code == alert.related_logistics_code).one_or_none()
        if item:
            context["logistics"] = {
                "code": item.code,
                "status": item.status,
                "stale_hours": item.stale_hours,
                "current_node": item.current_node,
            }
    if alert.object_type == "inventory":
        material = db.query(Material).filter(Material.code == alert.object_code).one_or_none()
        if material:
            inv = db.query(Inventory).filter(Inventory.material_id == material.id).one_or_none()
            if inv:
                context["inventory"] = {
                    "current_qty": inv.current_qty,
                    "safety_qty": inv.safety_qty,
                    "daily_consumption": inv.daily_consumption,
                    "available_days": inv.available_days,
                    "lead_time_days": inv.lead_time_days,
                    "in_transit_qty": inv.in_transit_qty,
                }
    if alert.object_type == "price":
        material = db.query(Material).filter(Material.code == alert.object_code).one_or_none()
        if material:
            price = db.query(PriceRecord).filter(PriceRecord.material_id == material.id).one_or_none()
            if price:
                context["price"] = {
                    "current_price": price.current_price,
                    "previous_price": price.previous_price,
                    "change_ratio": price.change_ratio,
                }
    return context


def mock_analysis(alert: Alert, context: dict) -> dict:
    if alert.object_code == "RM-102":
        return {
            "risk_level": "HIGH",
            "summary": "当前RM-102库存仅可支撑4天生产，而当前供应商预计6天后到货，存在约2天供应缺口。",
            "root_causes": ["当前库存持续下降", "供应商交付周期较长", "当前采购订单存在延期风险"],
            "impact": {"production": "HIGH", "delivery": "MEDIUM", "cost": "LOW"},
            "recommendations": ["联系供应商确认实际交付时间", "评估备用供应商", "调整生产计划"],
            "verification_questions": ["供应商当前生产进度如何？", "是否可以提前部分交付？"],
            "confidence": 0.91,
        }
    if alert.object_code == "RM-205":
        return {
            "risk_level": "MEDIUM",
            "summary": "当前采购价格较历史价格上涨8.6%。",
            "root_causes": ["原材料价格上涨", "供应商报价变化", "市场价格波动"],
            "impact": {"production": "LOW", "delivery": "LOW", "cost": "MEDIUM"},
            "recommendations": ["对比其他供应商报价", "核查近期市场价格", "评估采购策略"],
            "verification_questions": ["本次涨价是否有批量或交期变化？", "备用供应商的当前报价是多少？"],
            "confidence": 0.86,
        }
    snapshot = context.get("snapshot") or {}
    level = LEVEL_CODE.get(alert.risk_level, "MEDIUM")
    templates = {
        "库存不足": {
            "summary": alert.description or "库存低于安全水平，存在供应缺口。",
            "root_causes": ["当前库存低于安全库存", "可用天数不足以覆盖到货周期", "在途补充尚未到货"],
            "impact": {"production": level, "delivery": "MEDIUM", "cost": "LOW"},
            "recommendations": ["联系供应商确认交付", "查询备用供应商", "调整生产计划"],
            "verification_questions": ["当前在途订单是否可以提前？", "生产线是否可以临时切换物料？"],
            "confidence": 0.88,
        },
        "库存缺货": {
            "summary": alert.description or "物料已经缺货，需要立即补货。",
            "root_causes": ["现有库存消耗完毕", "补货订单未及时到货"],
            "impact": {"production": "HIGH", "delivery": "HIGH", "cost": "MEDIUM"},
            "recommendations": ["立即确认可供应来源", "评估紧急采购", "通知生产计划调整排程"],
            "verification_questions": ["是否已有紧急订单？", "停线影响的具体工单是哪些？"],
            "confidence": 0.9,
        },
        "采购延期": {
            "summary": alert.description or "采购订单预计到货晚于计划。",
            "root_causes": ["供应商交付进度滞后", "计划到货与预计到货出现偏差"],
            "impact": {"production": "MEDIUM", "delivery": level, "cost": "LOW"},
            "recommendations": ["向供应商确认最新交期", "评估分批到货", "同步生产与仓储计划"],
            "verification_questions": ["供应商当前生产进度如何？", "能否先交付部分数量？"],
            "confidence": 0.84,
        },
        "供应商延期": {
            "summary": alert.description or "供应商历史延期次数偏高。",
            "root_causes": ["历史延期次数累积", "交付稳定性下降"],
            "impact": {"production": "MEDIUM", "delivery": "MEDIUM", "cost": "LOW"},
            "recommendations": ["把该供应商列入重点观察", "核对未完成订单", "准备备用供应渠道"],
            "verification_questions": ["未完成订单的实际进度是什么？", "延期是否集中在某一类物料？"],
            "confidence": 0.8,
        },
        "供应商风险": {
            "summary": alert.description or "供应商综合风险评分偏高。",
            "root_causes": ["准时交付率下降", "历史延期或质量异常增加", "订单履约表现变弱"],
            "impact": {"production": "MEDIUM", "delivery": level, "cost": "LOW"},
            "recommendations": ["复核评分构成", "约谈供应商说明整改", "评估关键物料替代来源"],
            "verification_questions": ["质量异常是否已经关闭？", "未来两周能否恢复原有交期？"],
            "confidence": 0.83,
        },
        "物流停滞": {
            "summary": alert.description or "物流节点超过阈值没有更新。",
            "root_causes": ["物流轨迹长时间未更新", "货物可能停留在中转节点"],
            "impact": {"production": "MEDIUM", "delivery": level, "cost": "LOW"},
            "recommendations": ["联系承运商核实位置", "通知采购和仓库", "评估是否需要备用供应"],
            "verification_questions": ["承运商能否给出下一节点时间？", "货物是否已经异常滞留？"],
            "confidence": 0.87,
        },
        "价格异常": {
            "summary": alert.description or "采购价格相对上次发生变化。",
            "root_causes": ["供应商报价调整", "原材料市场价格波动"],
            "impact": {"production": "LOW", "delivery": "LOW", "cost": level if level != "LOW" else "MEDIUM"},
            "recommendations": ["对比其他供应商报价", "核查近期市场价格", "评估采购批次和策略"],
            "verification_questions": ["涨价是否对应规格或交期变化？", "是否存在可替代报价？"],
            "confidence": 0.82,
        },
    }
    chosen = templates.get(alert.alert_type, templates["采购延期"])
    summary = chosen["summary"]
    if snapshot.get("available_days") and snapshot.get("lead_time_days"):
        summary = (
            f"{alert.object_code} 当前可用约 {snapshot['available_days']} 天，"
            f"供应商预计 {snapshot['lead_time_days']} 天到货。"
        )
    return {
        "risk_level": level,
        "summary": summary,
        "root_causes": chosen["root_causes"],
        "impact": chosen["impact"],
        "recommendations": chosen["recommendations"],
        "verification_questions": chosen["verification_questions"],
        "confidence": chosen["confidence"],
    }


def parse_dify_output(payload: dict) -> dict:
    outputs = ((payload or {}).get("data") or {}).get("outputs") or {}
    raw = outputs.get("result") or outputs.get("text") or outputs.get("output") or outputs
    if isinstance(raw, str):
        raw = json.loads(raw)
    if not isinstance(raw, dict):
        raise RuntimeError("Dify 返回无法解析为结构化风险分析")
    return AIResult.model_validate(raw).model_dump()


def call_dify(alert: Alert, context: dict) -> dict:
    if settings.ai_provider.lower() != "dify":
        raise RuntimeError("当前 AI_PROVIDER 不是 dify")
    if not settings.dify_configured:
        raise RuntimeError("Dify 未配置完整，请设置 DIFY_BASE_URL、DIFY_API_KEY")
    url = settings.dify_base_url.rstrip("/") + "/v1/workflows/run"
    body = {
        "inputs": {
            "alert_id": alert.code,
            "alert_type": alert.alert_type,
            "context": json.dumps(context, ensure_ascii=False),
        },
        "response_mode": "blocking",
        "user": "scia",
    }
    try:
        response = httpx.post(
            url,
            headers={"Authorization": f"Bearer {settings.dify_api_key}", "Content-Type": "application/json"},
            json=body,
            timeout=45,
        )
        response.raise_for_status()
        payload = response.json()
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Dify 调用失败：{exc}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError("Dify 返回的不是合法 JSON") from exc
    try:
        return parse_dify_output(payload)
    except Exception as exc:
        raise RuntimeError(f"Dify 结果解析失败：{exc}") from exc


def next_analysis_code(db: Session, moment: datetime | None = None) -> str:
    moment = moment or now()
    prefix = f"AN-{moment.strftime('%Y%m%d')}-"
    rows = db.query(AlertAnalysis.code).filter(AlertAnalysis.code.like(prefix + "%")).all()
    number = 0
    for (code,) in rows:
        try:
            number = max(number, int(code.rsplit("-", 1)[-1]))
        except ValueError:
            continue
    return f"{prefix}{number + 1:03d}"


def analyze_alert(db: Session, alert: Alert, created_at: datetime | None = None) -> AlertAnalysis:
    context = build_context(db, alert)
    provider = (settings.ai_provider or "mock").strip().lower()
    if provider == "dify":
        result = call_dify(alert, context)
        used = "dify"
    else:
        result = mock_analysis(alert, context)
        used = "mock"
    checked = AIResult.model_validate(result).model_dump()
    moment = created_at or now()
    row = AlertAnalysis(
        code=next_analysis_code(db, moment),
        alert_id=alert.id,
        analysis_type=alert.alert_type,
        risk_level=checked["risk_level"],
        summary=checked["summary"],
        root_causes=checked["root_causes"],
        impact=checked["impact"],
        recommendations=checked["recommendations"],
        verification_questions=checked["verification_questions"],
        confidence=checked["confidence"],
        analyzed_at=moment,
        status="已完成",
        provider=used,
        raw_text=json.dumps(checked, ensure_ascii=False),
    )
    alert.ai_status = "已分析"
    db.add(row)
    add_log(db, "AI风险分析", alert.code, "成功", f"由 {used} 生成", moment)
    db.flush()
    return row
