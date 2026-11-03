from sqlalchemy.orm import Session

from app.models import Alert, RiskReport
from app.services.constants import DATA_CLOCK
from app.services.kpi import alert_summary, dashboard_overview, inventory_summary, logistics_summary, price_summary, purchase_summary, supplier_summary
from app.services.present import fmt_dt
from app.services.settings_store import add_log, get_setting, now

TITLES = {
    "daily": "供应链风险日报",
    "weekly": "供应链风险周报",
    "supplier": "供应商风险报告",
    "inventory": "库存风险报告",
    "purchase": "采购风险报告",
}


def _paragraphs(db: Session, report_type: str) -> list[dict]:
    overview = dashboard_overview(db)
    inventory = inventory_summary(db)
    purchase = purchase_summary(db)
    supplier = supplier_summary(db)
    logistics = logistics_summary(db)
    price = price_summary(db)
    alerts = alert_summary(db)
    highs = db.query(Alert).filter(Alert.risk_level == "高风险").order_by(Alert.discovered_at.desc()).limit(5).all()
    high_lines = [f"{item.code} {item.alert_type}：{item.object_name}。{item.description}" for item in highs] or ["当前没有高风险异常。"]
    focus = {
        "daily": "今天的监控覆盖采购、库存、供应商、物流和价格五个环节。",
        "weekly": "本周异常主要集中在库存覆盖天数和物流节点更新。",
        "supplier": "供应商部分按交付及时性、历史延期、质量异常和订单履约四项可解释评分观察。",
        "inventory": "库存部分按可用天数、安全库存和供应商到货周期判断缺口。",
        "purchase": "采购部分关注延期订单、到货偏差和价格上涨对成本的影响。",
    }[report_type]
    return [
        {
            "heading": "一、今日供应链整体情况",
            "paragraphs": [
                focus,
                f"当前监控供应商 {overview['supplier_count']} 家、物料 {overview['material_count']} 项、采购订单 {overview['purchase_order_count']} 笔。",
                f"发现异常 {alerts['total']} 条，其中高风险 {alerts['high']} 条、中风险 {alerts['medium']} 条、低风险 {alerts['low']} 条，待处理 {alerts['pending']} 条。",
            ],
        },
        {"heading": "二、高风险事件", "paragraphs": high_lines},
        {
            "heading": "三、库存风险",
            "paragraphs": [
                f"库存不足 {inventory['insufficient']} 项，严重不足 {inventory['severe']} 项，预计缺货 {inventory['stockout_soon']} 项，库存健康率 {inventory['health_rate']}%。",
                "RM-102 铜芯材料当前库存 120、安全库存 200、日均消耗 30，可用 4 天，供应商预计 6 天到货，存在供应缺口。",
            ],
        },
        {
            "heading": "四、供应商风险",
            "paragraphs": [
                f"供应商 {supplier['total']} 家，高风险 {supplier['high_risk']} 家，平均准时率 {supplier['avg_on_time_rate']}%，延期供应商 {supplier['delay_suppliers']} 家。",
                "评分由交付及时性 40%、历史延期 25%、质量异常 20%、订单履约 15% 组成。",
            ],
        },
        {
            "heading": "五、物流风险",
            "paragraphs": [
                f"运输订单 {logistics['total']} 笔，运输中 {logistics['in_transit']} 笔，运输异常 {logistics['exceptions']} 笔，物流停滞 {logistics['stalled']} 笔，平均运输时长 {logistics['avg_duration_days']} 天。",
                "LOG-20261102-001 已超过 48 小时没有节点更新，按物流停滞规则纳入异常。",
            ],
        },
        {
            "heading": "六、采购风险",
            "paragraphs": [
                f"采购订单 {purchase['total']} 笔，待交付 {purchase['pending_delivery']} 笔，延期 {purchase['delayed']} 笔，延期率 {purchase['delay_rate']}%，采购金额 ¥{purchase['amount']:,}。",
                "PO-20261101-001 计划 2026-11-01 到货，预计 2026-11-05 到货，延期 4 天。",
            ],
        },
        {
            "heading": "七、价格风险",
            "paragraphs": [
                f"价格监控物料 {price['monitored']} 项，上涨 {price['up']} 项，下降 {price['down']} 项，价格异常 {price['abnormal']} 项，变动物料平均采购成本变化 {round(price['avg_change_ratio'] * 100, 1):+}%。",
                "RM-205 电子控制模组上次采购价 100，当前 108.6，上涨 8.6%，按默认阈值记为中风险。",
            ],
        },
        {
            "heading": "八、建议措施",
            "paragraphs": [
                "优先处理高风险库存缺口，确认 RM-102 的实际交付时间。",
                "联系承运商核实停滞运单，并同步采购和仓库。",
                "对涨幅达到阈值的物料重新询价，比较备用供应商。",
                "规则负责发现异常，AI 只提供分析建议，最终处置由业务人员确认。",
            ],
        },
    ]


def generate_report(db: Session, report_type: str = "daily", at=None) -> RiskReport:
    if report_type not in TITLES:
        raise ValueError("不支持的报告类型")
    data_date = get_setting(db, "data_date", "2026-11-02") or "2026-11-02"
    alerts = alert_summary(db)
    overview = dashboard_overview(db)
    content = {
        "report_type": report_type,
        "title": f"{data_date} {TITLES[report_type]}",
        "date": data_date,
        "stats": {
            "monitored_objects": overview["material_count"],
            "alerts": alerts["total"],
            "high": alerts["high"],
            "medium": alerts["medium"],
            "handled": db.query(Alert).filter(Alert.status == "已处理").count(),
        },
        "sections": _paragraphs(db, report_type),
        "provider": "mock",
    }
    moment = at or now()
    if at is None and report_type == "daily" and db.query(RiskReport).count() == 0:
        moment = DATA_CLOCK
    report = RiskReport(
        report_type=report_type,
        title=content["title"],
        report_date=data_date,
        content=content,
        status="已生成",
        generated_at=moment,
    )
    db.add(report)
    add_log(db, "生成风险报告", report_type, "成功", content["title"], moment)
    db.flush()
    return report


def report_dict(report: RiskReport) -> dict:
    return {
        "id": report.id,
        "report_type": report.report_type,
        "title": report.title,
        "report_date": report.report_date,
        "content": report.content,
        "status": report.status,
        "generated_at": fmt_dt(report.generated_at),
    }
