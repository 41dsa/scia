from pydantic import BaseModel, Field


class AIAnalyzeRequest(BaseModel):
    alert_id: int | str


class WorkOrderCreate(BaseModel):
    alert_id: int | None = None
    object_type: str | None = None
    object_code: str | None = None
    department: str = "供应链管理部"
    owner: str = "供应链负责人"
    opinion: str = ""
    due_hours: int = Field(default=24, ge=1, le=240)


class WorkOrderAction(BaseModel):
    action: str
    opinion: str = ""
    delay_hours: int = Field(default=24, ge=1, le=240)


class RulePut(BaseModel):
    rules: dict[str, float]


class SystemPut(BaseModel):
    mock_rpa: bool | None = None
    company: str | None = None
    clear_mock_override: bool = False


class RpaTaskCreate(BaseModel):
    task_type: str
    trigger_mode: str = "手动"
    priority: str = "HIGH"
    name: str | None = None


class ReportGenerate(BaseModel):
    report_type: str = "daily"


class AIResult(BaseModel):
    risk_level: str
    summary: str
    root_causes: list[str]
    impact: dict[str, str]
    recommendations: list[str]
    verification_questions: list[str]
    confidence: float
