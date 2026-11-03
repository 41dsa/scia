from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    category: Mapped[str] = mapped_column(String(40), default="综合")
    contact: Mapped[str] = mapped_column(String(40), default="")
    phone: Mapped[str] = mapped_column(String(32), default="")
    city: Mapped[str] = mapped_column(String(40), default="")
    address: Mapped[str] = mapped_column(String(200), default="")
    lead_time_days: Mapped[int] = mapped_column(Integer, default=7)
    on_time_rate: Mapped[float] = mapped_column(Float, default=0)
    delay_count: Mapped[int] = mapped_column(Integer, default=0)
    quality_issues: Mapped[int] = mapped_column(Integer, default=0)
    fulfillment_rate: Mapped[float] = mapped_column(Float, default=100)
    order_count: Mapped[int] = mapped_column(Integer, default=0)
    materials_text: Mapped[str] = mapped_column(String(240), default="")
    risk_score: Mapped[float] = mapped_column(Float, default=0)
    risk_level: Mapped[str] = mapped_column(String(20), default="低风险", index=True)
    score_detail: Mapped[dict] = mapped_column(JSON, default=dict)
    last_cooperation_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Material(Base):
    __tablename__ = "materials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    category: Mapped[str] = mapped_column(String(40), default="通用物料")
    unit: Mapped[str] = mapped_column(String(16), default="件")
    spec: Mapped[str] = mapped_column(String(80), default="标准规格")


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (UniqueConstraint("material_id", name="uq_inventory_material"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    warehouse: Mapped[str] = mapped_column(String(40), default="原料仓")
    current_qty: Mapped[float] = mapped_column(Float, default=0)
    safety_qty: Mapped[float] = mapped_column(Float, default=0)
    daily_consumption: Mapped[float] = mapped_column(Float, default=1)
    in_transit_qty: Mapped[float] = mapped_column(Float, default=0)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=7)
    available_days: Mapped[float] = mapped_column(Float, default=0)
    eta_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(20), default="正常", index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime)
    consumption_30d: Mapped[list] = mapped_column(JSON, default=list)

    material: Mapped[Material] = relationship()
    supplier: Mapped[Supplier] = relationship()


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), index=True)
    qty: Mapped[float] = mapped_column(Float, default=0)
    delivered_qty: Mapped[float] = mapped_column(Float, default=0)
    plan_arrival: Mapped[date] = mapped_column(Date)
    eta_arrival: Mapped[date] = mapped_column(Date)
    amount: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), index=True)
    risk_level: Mapped[str] = mapped_column(String(20), default="正常", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)

    supplier: Mapped[Supplier] = relationship()
    material: Mapped[Material] = relationship()


class Logistics(Base):
    __tablename__ = "logistics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    purchase_order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), index=True)
    carrier: Mapped[str] = mapped_column(String(40), default="")
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    eta: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    current_node: Mapped[str] = mapped_column(String(80), default="")
    last_updated_at: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20), index=True)
    risk_level: Mapped[str] = mapped_column(String(20), default="正常", index=True)
    stale_hours: Mapped[float] = mapped_column(Float, default=0)
    duration_days: Mapped[float] = mapped_column(Float, default=0)

    purchase_order: Mapped[PurchaseOrder] = relationship()
    supplier: Mapped[Supplier] = relationship()
    material: Mapped[Material] = relationship()


class PriceRecord(Base):
    __tablename__ = "price_records"
    __table_args__ = (UniqueConstraint("material_id", name="uq_price_material"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    current_price: Mapped[float] = mapped_column(Float, default=0)
    previous_price: Mapped[float] = mapped_column(Float, default=0)
    change_amount: Mapped[float] = mapped_column(Float, default=0)
    change_ratio: Mapped[float] = mapped_column(Float, default=0)
    risk_level: Mapped[str] = mapped_column(String(20), default="正常", index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime)
    monitored: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    history: Mapped[list] = mapped_column(JSON, default=list)

    material: Mapped[Material] = relationship()
    supplier: Mapped[Supplier] = relationship()


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    risk_level: Mapped[str] = mapped_column(String(20), index=True)
    alert_type: Mapped[str] = mapped_column(String(32), index=True)
    object_type: Mapped[str] = mapped_column(String(32), index=True)
    object_code: Mapped[str] = mapped_column(String(40), index=True)
    object_name: Mapped[str] = mapped_column(String(160), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    discovered_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    ai_status: Mapped[str] = mapped_column(String(20), default="未分析")
    status: Mapped[str] = mapped_column(String(20), default="待处理", index=True)
    rule_name: Mapped[str] = mapped_column(String(80), default="")
    rule_detail: Mapped[str] = mapped_column(Text, default="")
    cause: Mapped[str] = mapped_column(Text, default="")
    impact: Mapped[dict] = mapped_column(JSON, default=dict)
    suggestions: Mapped[list] = mapped_column(JSON, default=list)
    related_po_code: Mapped[str] = mapped_column(String(40), default="")
    related_supplier_code: Mapped[str] = mapped_column(String(40), default="")
    related_logistics_code: Mapped[str] = mapped_column(String(40), default="")
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)

    analyses: Mapped[list["AlertAnalysis"]] = relationship(back_populates="alert")
    work_orders: Mapped[list["WorkOrder"]] = relationship(back_populates="alert")


class AlertAnalysis(Base):
    __tablename__ = "alert_analysis"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id"), index=True)
    analysis_type: Mapped[str] = mapped_column(String(40), default="风险分析")
    risk_level: Mapped[str] = mapped_column(String(20), default="LOW")
    summary: Mapped[str] = mapped_column(Text, default="")
    root_causes: Mapped[list] = mapped_column(JSON, default=list)
    impact: Mapped[dict] = mapped_column(JSON, default=dict)
    recommendations: Mapped[list] = mapped_column(JSON, default=list)
    verification_questions: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[float] = mapped_column(Float, default=0)
    analyzed_at: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20), default="已完成")
    provider: Mapped[str] = mapped_column(String(20), default="mock")
    raw_text: Mapped[str] = mapped_column(Text, default="")

    alert: Mapped[Alert] = relationship(back_populates="analyses")


class WorkOrder(Base):
    __tablename__ = "work_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    alert_id: Mapped[int | None] = mapped_column(ForeignKey("alerts.id"), nullable=True, index=True)
    risk_level: Mapped[str] = mapped_column(String(20), default="低风险")
    alert_type: Mapped[str] = mapped_column(String(32), default="")
    department: Mapped[str] = mapped_column(String(40), default="供应链管理部")
    owner: Mapped[str] = mapped_column(String(40), default="供应链负责人")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    due_at: Mapped[datetime] = mapped_column(DateTime)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    opinion: Mapped[str] = mapped_column(Text, default="")
    attachments: Mapped[list] = mapped_column(JSON, default=list)
    handling_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)

    alert: Mapped[Alert | None] = relationship(back_populates="work_orders")
    logs: Mapped[list["WorkOrderLog"]] = relationship(back_populates="work_order")


class WorkOrderLog(Base):
    __tablename__ = "work_order_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    work_order_id: Mapped[int] = mapped_column(ForeignKey("work_orders.id"), index=True)
    action: Mapped[str] = mapped_column(String(40))
    operator: Mapped[str] = mapped_column(String(40), default="供应链负责人")
    content: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime)

    work_order: Mapped[WorkOrder] = relationship(back_populates="logs")


class RpaTask(Base):
    __tablename__ = "rpa_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    robot_name: Mapped[str] = mapped_column(String(40), index=True)
    task_type: Mapped[str] = mapped_column(String(40), index=True)
    trigger_mode: Mapped[str] = mapped_column(String(20), default="手动")
    status: Mapped[str] = mapped_column(String(20), default="待执行", index=True)
    priority: Mapped[str] = mapped_column(String(20), default="NORMAL")
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    result: Mapped[str] = mapped_column(Text, default="")
    output_file: Mapped[str] = mapped_column(String(160), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    step_logs: Mapped[list] = mapped_column(JSON, default=list)
    result_imported: Mapped[bool] = mapped_column(Boolean, default=False)
    message: Mapped[str] = mapped_column(Text, default="")


class RpaRun(Base):
    __tablename__ = "rpa_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("rpa_tasks.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    log: Mapped[str] = mapped_column(Text, default="")


class RpaFile(Base):
    __tablename__ = "rpa_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("rpa_tasks.id"), index=True)
    file_type: Mapped[str] = mapped_column(String(40), default="")
    path: Mapped[str] = mapped_column(String(240), default="")
    records: Mapped[int] = mapped_column(Integer, default=0)


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    source_type: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(20), default="正常")
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    frequency: Mapped[str] = mapped_column(String(20), default="每日")
    record_count: Mapped[int] = mapped_column(Integer, default=0)
    owner: Mapped[str] = mapped_column(String(40), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    sync_mode: Mapped[str] = mapped_column(String(40), default="Mock 同步")
    error_log: Mapped[str] = mapped_column(Text, default="")
    sync_logs: Mapped[list] = mapped_column(JSON, default=list)


class RiskRule(Base):
    __tablename__ = "risk_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    value: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(16), default="")
    description: Mapped[str] = mapped_column(String(200), default="")
    group_name: Mapped[str] = mapped_column(String(32), default="general")


class OperationLog(Base):
    __tablename__ = "operation_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(40), default="供应链负责人")
    action: Mapped[str] = mapped_column(String(80))
    object_code: Mapped[str] = mapped_column(String(40), default="")
    result: Mapped[str] = mapped_column(String(20), default="成功")
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class RiskReport(Base):
    __tablename__ = "risk_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_type: Mapped[str] = mapped_column(String(32), index=True)
    title: Mapped[str] = mapped_column(String(120))
    report_date: Mapped[str] = mapped_column(String(20))
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="已生成")
    generated_at: Mapped[datetime] = mapped_column(DateTime)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    value: Mapped[str] = mapped_column(Text, default="")
