from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from backend.app.vectorstore.models import Principal, RetrievalFilters


class ToolContext(BaseModel):
    request_id: UUID
    knowledge_base_id: UUID
    principal: Principal


class ToolExecution(BaseModel):
    sequence: int
    tool_name: str
    arguments: dict[str, Any]
    result: dict[str, Any]
    latency_ms: float


class TroubleshootingHypothesis(BaseModel):
    priority: int = Field(ge=1)
    cause: str = Field(min_length=1)
    evidence: list[str]
    checks: list[str] = Field(min_length=1)
    expected_result: str = Field(min_length=1)


class TroubleshootingPlan(BaseModel):
    summary: str = Field(min_length=1)
    hypotheses: list[TroubleshootingHypothesis]
    missing_information: list[str]


class AgentResult(BaseModel):
    plan: TroubleshootingPlan
    tool_executions: list[ToolExecution]
    abstained: bool = False
    prompt: dict[str, object] = Field(default_factory=dict, exclude=True)
    token_usage: dict[str, int] = Field(default_factory=dict, exclude=True)
    generation_latency_ms: float | None = Field(default=None, exclude=True)
    first_token_latency_ms: float | None = Field(default=None, exclude=True)


class AgentFilters(BaseModel):
    project: str | None = None
    version: str | None = None
    module: str | None = None
    document_type: str | None = None
    status: str | None = "active"

    def to_retrieval_filters(self) -> RetrievalFilters:
        return RetrievalFilters(**self.model_dump())
