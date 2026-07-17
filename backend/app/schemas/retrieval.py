from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class RetrievalFilterRequest(BaseModel):
    project: str | None = None
    version: str | None = None
    module: str | None = None
    document_type: str | None = None
    status: str | None = "active"


class RetrievalRequest(BaseModel):
    knowledge_base_id: UUID
    query: str = Field(min_length=1, max_length=2000)
    filters: RetrievalFilterRequest = Field(default_factory=RetrievalFilterRequest)
    candidate_limit: int = Field(default=20, ge=1, le=100)
    top_k: int = Field(default=8, ge=1, le=20)
    score_threshold: float | None = None
    mode: Literal["dense", "hybrid", "hybrid_rerank"] = "hybrid_rerank"


class RetrievalHitResponse(BaseModel):
    chunk_id: UUID
    document_id: UUID
    score: float
    retrieval_score: float | None
    rerank_score: float | None
    title: str
    heading_path: list[str]
    content: str
    metadata: dict[str, Any]


class RetrievalResponse(BaseModel):
    query: str
    hits: list[RetrievalHitResponse]
    latency_ms: float
