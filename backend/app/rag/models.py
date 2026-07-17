from uuid import UUID

from pydantic import BaseModel, Field


class Citation(BaseModel):
    citation_id: int
    chunk_id: UUID
    document_id: UUID
    title: str
    heading_path: list[str]
    content: str
    retrieval_score: float | None
    rerank_score: float | None


class RagResult(BaseModel):
    answer: str
    citations: list[Citation]
    abstained: bool
    retrieval_latency_ms: float
    rewritten_query: str | None = None
    prompt: dict[str, object] = Field(default_factory=dict, exclude=True)
    token_usage: dict[str, int] = Field(default_factory=dict, exclude=True)
    generation_latency_ms: float | None = Field(default=None, exclude=True)
    first_token_latency_ms: float | None = Field(default=None, exclude=True)
    retrieval_hits: list[dict[str, object]] = Field(default_factory=list, exclude=True)
