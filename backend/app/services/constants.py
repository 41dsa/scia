from datetime import datetime

DATA_CLOCK = datetime(2026, 11, 2, 8, 45, 12)
DATA_DATE = "2026-11-02"

OPEN_PO_STATUSES = ("待确认", "采购中", "生产中", "运输中", "部分到货")
PO_STATUSES = ("待确认", "采购中", "生产中", "运输中", "部分到货", "已完成", "延期")
LOGISTICS_STATUSES = ("待发货", "运输中", "到达中转站", "派送中", "已到货", "异常")
ALERT_TYPES = ("库存不足", "库存缺货", "采购延期", "供应商延期", "物流停滞", "价格异常", "供应商风险")
RISK_LEVELS = ("正常", "低风险", "中风险", "高风险", "严重风险")
WO_STATUSES = ("待处理", "处理中", "待确认", "已完成")

ROBOTS = {
    "COLLECT_INVENTORY": ("库存巡检员", "库存巡检"),
    "COLLECT_PURCHASE_ORDERS": ("采购数据采集员", "采购订单采集"),
    "COLLECT_SUPPLIERS": ("供应商数据采集员", "供应商主数据同步"),
    "COLLECT_LOGISTICS": ("物流数据采集员", "物流节点采集"),
}

LEVEL_CODE = {
    "严重风险": "CRITICAL",
    "高风险": "HIGH",
    "中风险": "MEDIUM",
    "低风险": "LOW",
    "正常": "LOW",
}

DEPT_OWNER = {
    "库存不足": ("仓储部", "陈敏"),
    "库存缺货": ("仓储部", "陈敏"),
    "采购延期": ("采购部", "王磊"),
    "供应商延期": ("采购部", "王磊"),
    "供应商风险": ("采购部", "王磊"),
    "物流停滞": ("物流部", "周宁"),
    "价格异常": ("采购部", "李倩"),
}

DEFAULT_RULES = [
    ("inventory_high_days", "库存高风险阈值", 3, "天", "可用天数低于该值记为高风险", "inventory"),
    ("inventory_mid_days", "库存中风险阈值", 7, "天", "可用天数低于该值记为中风险", "inventory"),
    ("inventory_gap_days", "供应缺口升级天数", 2, "天", "可用天数少于到货周期，且缺口达到该值时升级为高风险", "inventory"),
    ("logistics_stall_hours", "物流停滞时间", 48, "小时", "超过该时长没有物流更新，记为物流停滞", "logistics"),
    ("logistics_high_hours", "物流高风险停滞时间", 72, "小时", "停滞达到该时长记为高风险", "logistics"),
    ("price_mid_ratio", "价格上涨中风险阈值", 5, "%", "上涨达到该比例记为中风险", "price"),
    ("price_high_ratio", "价格上涨高风险阈值", 10, "%", "上涨达到该比例记为高风险", "price"),
    ("supplier_delay_days", "供应商延期阈值", 3, "天", "采购延期达到该天数记为高风险", "purchase"),
    ("supplier_mid_score", "供应商中风险分数", 30, "分", "评分达到该值记为中风险", "supplier"),
    ("supplier_high_score", "供应商高风险分数", 60, "分", "评分达到该值记为高风险", "supplier"),
    ("supplier_severe_score", "供应商严重风险分数", 80, "分", "评分达到该值记为严重风险", "supplier"),
    ("weight_timeliness", "交付及时性权重", 40, "%", "供应商评分中交付及时性所占权重", "supplier"),
    ("weight_delay", "历史延期权重", 25, "%", "供应商评分中历史延期所占权重", "supplier"),
    ("weight_quality", "质量异常权重", 20, "%", "供应商评分中质量异常所占权重", "supplier"),
    ("weight_fulfillment", "订单履约权重", 15, "%", "供应商评分中订单履约所占权重", "supplier"),
]
