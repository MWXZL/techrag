from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ToolCallResponse(BaseModel):
    id: UUID
    sequence: int
    tool_name: str
    arguments: dict[str, object]
    result: dict[str, object]
    status: str
    error_code: str | None
    latency_ms: float
    created_at: datetime

    model_config = {"from_attributes": True}


class TraceResponse(BaseModel):
    request_id: UUID
    user_id: UUID
    knowledge_base_id: UUID
    session_id: UUID | None
    query: str
    rewritten_query: str | None
    operation: str
    replay_of: UUID | None
    filters: dict[str, object]
    retrieval_results: list[dict[str, object]]
    answer: str | None
    status: str
    error_code: str | None
    retrieval_latency_ms: float | None
    generation_latency_ms: float | None
    first_token_latency_ms: float | None
    total_latency_ms: float | None
    prompt: dict[str, object]
    token_usage: dict[str, object]
    created_at: datetime
    tool_calls: list[ToolCallResponse] = Field(default_factory=list)

    model_config = {"from_attributes": True}
