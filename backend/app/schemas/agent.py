from uuid import UUID

from pydantic import BaseModel, Field

from backend.app.agent.models import AgentFilters, ToolExecution, TroubleshootingPlan


class TroubleshootingRequest(BaseModel):
    knowledge_base_id: UUID
    issue: str = Field(min_length=1, max_length=4000)
    filters: AgentFilters = Field(default_factory=AgentFilters)
    from_version: str | None = Field(default=None, max_length=80)
    to_version: str | None = Field(default=None, max_length=80)


class TroubleshootingResponse(BaseModel):
    request_id: UUID
    plan: TroubleshootingPlan
    tool_executions: list[ToolExecution]
    abstained: bool
