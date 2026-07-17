from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)


class KnowledgeBaseResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    embedding_model: str
    owner_id: UUID
    created_at: datetime

    model_config = {"from_attributes": True}
