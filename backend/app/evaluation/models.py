from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from backend.app.schemas.retrieval import RetrievalFilterRequest


class EvaluationCase(BaseModel):
    id: str = Field(min_length=1, max_length=160)
    question: str = Field(min_length=1, max_length=4000)
    filters: RetrievalFilterRequest = Field(default_factory=RetrievalFilterRequest)
    relevant_chunk_ids: list[UUID] = Field(default_factory=list)
    forbidden_chunk_ids: list[UUID] = Field(default_factory=list)
    reference_answer: str | None = None
    must_cite: bool = True
    should_abstain: bool = False
    category: str = Field(min_length=1, max_length=80)


class EvaluationRunInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    knowledge_base_id: UUID
    mode: Literal[
        "dense",
        "hybrid",
        "hybrid_rerank",
        "hybrid_no_metadata_filter",
    ] = "hybrid_rerank"
    candidate_limit: int = Field(default=20, ge=1, le=100)
    top_k: int = Field(default=10, ge=1, le=20)
    cases: list[EvaluationCase] = Field(min_length=1, max_length=500)
