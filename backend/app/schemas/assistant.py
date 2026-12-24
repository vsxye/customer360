from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, computed_field, field_validator

DashboardId = Literal[
    "all-scope",
    "customer-360",
    "ceo",
    "cfo",
    "rm",
    "head-of-business",
    "marketing",
    "credit",
    "agency-banking",
]


class LangGraphStep(BaseModel):
    node: str
    status: Literal["ok", "fallback", "skipped"]
    detail: str


class ReportWidget(BaseModel):
    id: str = Field(max_length=128)
    title: str = Field(max_length=200)
    source: str = Field(default="workspace", max_length=80)
    tool: str = Field(default="", max_length=64)
    chart_type: str = Field(default="auto", max_length=32)
    as_of_date: str = Field(default="", max_length=10)
    description: str = Field(default="", max_length=4000)
    rows: list[dict[str, str | int | float | bool | None]] = Field(default_factory=list, max_length=100)


class AssistantQueryRequest(BaseModel):
    prompt: str = Field(default="", max_length=2000)
    dashboard_id: DashboardId = "all-scope"
    cif: str = Field(default="", max_length=64)
    account_no: str = Field(default="", max_length=64)
    account_id: str = Field(default="", pattern=r"^(?:[0-9a-f]{32})?$")
    rm_id: str = Field(default="", pattern=r"^[A-Za-z0-9_-]{0,64}$")
    branch_code: str = Field(default="", pattern=r"^[A-Za-z0-9_-]{0,64}$")
    currency: str = Field(default="", pattern=r"^(?:[A-Za-z]{3})?$")
    confirm_switch: bool = Field(default=False, strict=True)
    thread_id: str = Field(default="default-thread", max_length=128)
    chart_override: str = "auto"
    width_override: str = "auto"
    force_fallback: bool = False
    narrate: bool = True
    as_of_date: date = date(2025, 12, 31)

    @field_validator("as_of_date", mode="before")
    @classmethod
    def validate_report_date(cls, value):
        if type(value) is date or (
            isinstance(value, str) and len(value) == 10 and value[4] == value[7] == "-"
        ):
            return value
        raise ValueError("Use a reporting date in YYYY-MM-DD format.")

    demo: bool = False
    metric_ids: list[str] = Field(default_factory=list, max_length=16)
    previous_metric_ids: list[str] = Field(default_factory=list, max_length=16)
    conversation_history: list[dict[str, str]] = Field(default_factory=list, max_length=20)
    report_widgets: list[ReportWidget] = Field(default_factory=list, max_length=16)
    active_widgets: list[dict[str, str]] = Field(default_factory=list, max_length=60)


class AssistantQueryResponse(BaseModel):
    audit_ref: str | None = None
    widget_ids: list[str]
    used_fallback: bool
    confidence: float
    summary: str
    thread_id: str
    cached: bool = False
    model: str
    mode: str = "analytics"
    trace: list[LangGraphStep]
    datasets: dict[str, Any] = Field(default_factory=dict)
    ui_actions: list[dict[str, Any]] = Field(default_factory=list)
    custom_widgets: list[dict[str, Any]] = Field(default_factory=list)
    credit_assessment: dict[str, Any] | None = None
    email_draft: dict[str, Any] | None = None
    as_of_date: date | None = None
    presentation: Literal["chat", "canvas", "confirm", "clarify"] = "chat"
    context: dict[str, str] = Field(default_factory=dict)
    agent: dict[str, Any] = Field(default_factory=dict)
    choices: list[dict[str, str]] = Field(default_factory=list)
    account_selection: Literal["one", "one_or_all"] | None = None
    demo: bool = False

    @computed_field
    @property
    def requery(self) -> Literal["edit", "new"] | None:
        """Offer an explicit next step without sending prompts or replaying commands."""
        if self.presentation == "confirm" or self.ui_actions:
            return None
        if self.used_fallback:
            return "new"
        if (
            self.presentation == "clarify"
            or any(
                isinstance(data, dict) and data.get("source") in {"unsupported", "unavailable"}
                for data in self.datasets.values()
            )
            or any(step.node == "answer" and step.status == "fallback" for step in self.trace)
        ):
            return "edit"
        return None


class HealthResponse(BaseModel):
    release: str = "2026.12.24.2"
    status: str
    mode: str
    services: dict[str, str]
