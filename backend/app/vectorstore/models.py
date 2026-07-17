from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class SparseValues(BaseModel):
    indices: list[int]
    values: list[float]

    @model_validator(mode="after")
    def validate_lengths(self) -> "SparseValues":
        if len(self.indices) != len(self.values):
            raise ValueError("sparse indices and values must have equal lengths")
        return self


class ChunkVector(BaseModel):
    chunk_id: UUID
    document_id: UUID
    knowledge_base_id: UUID
    dense: list[float]
    sparse: SparseValues
    payload: dict[str, Any] = Field(default_factory=dict)


class Principal(BaseModel):
    user_id: UUID
    group_ids: list[UUID] = Field(default_factory=list)
    role: Literal["admin", "member"] = "member"


class RetrievalFilters(BaseModel):
    project: str | None = None
    version: str | None = None
    module: str | None = None
    document_type: str | None = None
    status: str | None = "active"


class SearchHit(BaseModel):
    chunk_id: UUID
    document_id: UUID
    score: float
    retrieval_score: float | None = None
    rerank_score: float | None = None
    payload: dict[str, Any]
