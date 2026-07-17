from uuid import UUID

from pydantic import BaseModel, Field

from backend.app.rag.models import Citation
from backend.app.schemas.retrieval import RetrievalFilterRequest


class ChatRequest(BaseModel):
    knowledge_base_id: UUID
    session_id: UUID | None = None
    query: str = Field(min_length=1, max_length=4000)
    filters: RetrievalFilterRequest = Field(default_factory=RetrievalFilterRequest)
    candidate_limit: int = Field(default=20, ge=1, le=100)
    top_k: int = Field(default=6, ge=1, le=12)
    score_threshold: float | None = None


class ChatResponse(BaseModel):
    request_id: str
    answer: str
    citations: list[Citation]
    abstained: bool
    retrieval_latency_ms: float
