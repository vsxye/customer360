from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field

DashboardId = Literal[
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


class AssistantQueryRequest(BaseModel):
    prompt: str = Field(default="", max_length=2000)
    dashboard_id: DashboardId = "customer-360"
    cif: str = Field(min_length=1, max_length=64)
    account_no: str = Field(default="", max_length=64)
    thread_id: str = Field(default="default-thread", max_length=128)
    chart_override: str = "auto"
    width_override: str = "auto"
    force_fallback: bool = False
    narrate: bool = True
    as_of_date: date = date(2025, 12, 31)
    demo: bool = False
    metric_ids: list[str] = Field(default_factory=list, max_length=16)
    previous_metric_ids: list[str] = Field(default_factory=list, max_length=16)
    conversation_history: list[dict[str, str]] = Field(default_factory=list, max_length=20)
    active_widgets: list[dict[str, str]] = Field(default_factory=list, max_length=60)


class AssistantQueryResponse(BaseModel):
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
    as_of_date: date | None = None


class HealthResponse(BaseModel):
    release: str = "2026.12.23.5"
    status: str
    mode: str
    services: dict[str, str]
