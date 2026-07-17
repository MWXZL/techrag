from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from backend.app.evaluation.models import EvaluationRunInput


class EvaluationCaseResultResponse(BaseModel):
    id: UUID
    case_id: str
    category: str
    question: str
    relevant_chunk_ids: list[str]
    retrieved_chunk_ids: list[str]
    case_metrics: dict[str, Any]
    latency_ms: float | None
    error_code: str | None

    model_config = {"from_attributes": True}


class EvaluationRunResponse(BaseModel):
    id: UUID
    user_id: UUID
    knowledge_base_id: UUID
    name: str
    mode: str
    status: str
    case_count: int
    completed_count: int
    configuration: dict[str, Any]
    metrics: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    results: list[EvaluationCaseResultResponse] = Field(default_factory=list)

    model_config = {"from_attributes": True}


EvaluationRunRequest = EvaluationRunInput
