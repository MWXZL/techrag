from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class DocumentIngestionResponse(BaseModel):
    document_id: UUID
    title: str
    chunk_count: int
    duplicate: bool


class DocumentResponse(BaseModel):
    id: UUID
    knowledge_base_id: UUID
    filename: str
    title: str
    document_type: str
    project: str | None
    version: str | None
    module: str | None
    status: str
    visibility: str
    ingestion_status: str
    ingestion_duration_ms: float | None
    error_message: str | None
    chunk_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ChunkResponse(BaseModel):
    id: UUID
    ordinal: int
    heading_path: list[str]
    content: str
    token_count: int
    custom_metadata: dict[str, Any]

    model_config = {"from_attributes": True}


class DocumentDetailResponse(DocumentResponse):
    chunks: list[ChunkResponse]


class IngestionJobResponse(BaseModel):
    document_id: UUID
    knowledge_base_id: UUID
    status: str
    error_message: str | None
    duration_ms: float | None
    chunk_count: int
    created_at: datetime
    updated_at: datetime
