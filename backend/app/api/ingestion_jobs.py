from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.documents import _apply_document_acl
from backend.app.core.errors import AppError
from backend.app.core.security import get_current_principal
from backend.app.db.models import Chunk, Document
from backend.app.db.session import get_db_session
from backend.app.schemas.document import IngestionJobResponse
from backend.app.vectorstore.models import Principal

router = APIRouter(prefix="/api/v1/ingestion-jobs", tags=["ingestion-jobs"])


@router.get("/{document_id}", response_model=IngestionJobResponse)
async def get_ingestion_job(
    document_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> IngestionJobResponse:
    document = await session.scalar(
        _apply_document_acl(select(Document).where(Document.id == document_id), principal)
    )
    if document is None:
        raise AppError(
            code="INGESTION_JOB_NOT_FOUND",
            message="ingestion job does not exist or is not accessible",
            status_code=404,
        )
    chunk_count = await session.scalar(
        select(func.count(Chunk.id)).where(Chunk.document_id == document_id)
    )
    return IngestionJobResponse(
        document_id=document.id,
        knowledge_base_id=document.knowledge_base_id,
        status=document.ingestion_status,
        error_message=document.error_message,
        duration_ms=document.ingestion_duration_ms,
        chunk_count=chunk_count or 0,
        created_at=document.created_at,
        updated_at=document.updated_at,
    )
