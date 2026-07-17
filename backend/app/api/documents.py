import json
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import AppError
from backend.app.core.security import get_current_principal
from backend.app.db.models import Chunk, Document, DocumentPermission, KnowledgeBase
from backend.app.db.session import get_db_session
from backend.app.ingestion.factory import get_ingestion_pipeline
from backend.app.ingestion.pipeline import IngestionCommand, IngestionPipeline
from backend.app.schemas.document import (
    ChunkResponse,
    DocumentDetailResponse,
    DocumentIngestionResponse,
    DocumentResponse,
)
from backend.app.vectorstore.models import Principal

router = APIRouter(prefix="/api/v1/knowledge-bases", tags=["documents"])


@router.get("/{knowledge_base_id}/documents", response_model=list[DocumentResponse])
async def list_documents(
    knowledge_base_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[DocumentResponse]:
    statement = select(Document).where(Document.knowledge_base_id == knowledge_base_id)
    statement = _apply_document_acl(statement, principal)
    documents = list(await session.scalars(statement.order_by(Document.created_at.desc())))
    counts: dict[UUID, int] = {}
    if documents:
        rows = await session.execute(
            select(Chunk.document_id, func.count(Chunk.id))
            .where(Chunk.document_id.in_([document.id for document in documents]))
            .group_by(Chunk.document_id)
        )
        counts = {document_id: count for document_id, count in rows}
    return [
        DocumentResponse(
            **DocumentResponse.model_validate(document).model_dump(exclude={"chunk_count"}),
            chunk_count=counts.get(document.id, 0),
        )
        for document in documents
    ]


@router.get(
    "/{knowledge_base_id}/documents/{document_id}",
    response_model=DocumentDetailResponse,
)
async def get_document(
    knowledge_base_id: UUID,
    document_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> DocumentDetailResponse:
    statement = select(Document).where(
        Document.id == document_id,
        Document.knowledge_base_id == knowledge_base_id,
    )
    document = await session.scalar(_apply_document_acl(statement, principal))
    if document is None:
        raise AppError(
            code="DOCUMENT_NOT_FOUND",
            message="document does not exist or is not accessible",
            status_code=404,
        )
    chunks = list(
        await session.scalars(
            select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.ordinal.asc())
        )
    )
    return DocumentDetailResponse(
        **DocumentResponse.model_validate(document).model_dump(exclude={"chunk_count"}),
        chunk_count=len(chunks),
        chunks=[ChunkResponse.model_validate(chunk) for chunk in chunks],
    )


@router.post(
    "/{knowledge_base_id}/documents",
    response_model=DocumentIngestionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    knowledge_base_id: UUID,
    file: Annotated[UploadFile, File()],
    document_type: Annotated[str, Form(min_length=1, max_length=80)],
    principal: Annotated[Principal, Depends(get_current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    pipeline: Annotated[IngestionPipeline, Depends(get_ingestion_pipeline)],
    project: Annotated[str | None, Form(max_length=160)] = None,
    version: Annotated[str | None, Form(max_length=80)] = None,
    module: Annotated[str | None, Form(max_length=160)] = None,
    document_status: Annotated[Literal["active", "deprecated", "draft"], Form()] = "active",
    visibility: Annotated[Literal["public", "private", "group"], Form()] = "private",
    allowed_group_ids: Annotated[str | None, Form()] = None,
) -> DocumentIngestionResponse:
    knowledge_base = await session.get(KnowledgeBase, knowledge_base_id)
    if knowledge_base is None:
        raise AppError(
            code="KNOWLEDGE_BASE_NOT_FOUND",
            message="knowledge base does not exist",
            status_code=404,
        )
    if principal.role != "admin" and knowledge_base.owner_id != principal.user_id:
        raise AppError(code="FORBIDDEN", message="knowledge base access denied", status_code=403)

    content = await file.read(settings.max_upload_bytes + 1)
    await file.close()
    if len(content) > settings.max_upload_bytes:
        raise AppError(
            code="FILE_TOO_LARGE",
            message=f"file exceeds {settings.max_upload_bytes} bytes",
            status_code=413,
        )
    group_ids = _parse_group_ids(allowed_group_ids)
    if visibility == "group" and not group_ids:
        raise AppError(
            code="GROUP_VISIBILITY_REQUIRES_GROUP",
            message="group visibility requires at least one allowed group",
            status_code=422,
        )

    result = await pipeline.ingest(
        IngestionCommand(
            knowledge_base_id=knowledge_base_id,
            owner_id=principal.user_id,
            filename=file.filename or "document",
            content=content,
            document_type=document_type,
            project=project,
            version=version,
            module=module,
            status=document_status,
            visibility=visibility,
            allowed_group_ids=group_ids,
        )
    )
    return DocumentIngestionResponse(
        document_id=result.document_id,
        title=result.title,
        chunk_count=result.chunk_count,
        duplicate=result.duplicate,
    )


@router.post(
    "/{knowledge_base_id}/documents/{document_id}/reindex",
    response_model=DocumentIngestionResponse,
)
async def reindex_document(
    knowledge_base_id: UUID,
    document_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    pipeline: Annotated[IngestionPipeline, Depends(get_ingestion_pipeline)],
) -> DocumentIngestionResponse:
    await _get_manageable_document(knowledge_base_id, document_id, principal, session)
    result = await pipeline.reindex(document_id)
    return DocumentIngestionResponse(
        document_id=result.document_id,
        title=result.title,
        chunk_count=result.chunk_count,
        duplicate=False,
    )


@router.delete(
    "/{knowledge_base_id}/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_document(
    knowledge_base_id: UUID,
    document_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    pipeline: Annotated[IngestionPipeline, Depends(get_ingestion_pipeline)],
) -> None:
    await _get_manageable_document(knowledge_base_id, document_id, principal, session)
    await pipeline.delete(document_id)


async def _get_manageable_document(
    knowledge_base_id: UUID,
    document_id: UUID,
    principal: Principal,
    session: AsyncSession,
) -> Document:
    document = await session.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.knowledge_base_id == knowledge_base_id,
        )
    )
    if document is None:
        raise AppError(
            code="DOCUMENT_NOT_FOUND", message="document does not exist", status_code=404
        )
    if principal.role != "admin" and document.owner_id != principal.user_id:
        raise AppError(code="FORBIDDEN", message="document management denied", status_code=403)
    return document


def _parse_group_ids(raw: str | None) -> list[UUID]:
    if raw is None or not raw.strip():
        return []
    try:
        values = json.loads(raw)
        if not isinstance(values, list):
            raise ValueError
        return [UUID(str(value)) for value in values]
    except (json.JSONDecodeError, TypeError, ValueError) as error:
        raise AppError(
            code="INVALID_GROUP_IDS",
            message="allowed_group_ids must be a JSON array of UUIDs",
            status_code=422,
        ) from error


def _apply_document_acl(
    statement: Select[tuple[Document]], principal: Principal
) -> Select[tuple[Document]]:
    if principal.role == "admin":
        return statement
    conditions = [
        Document.visibility == "public",
        Document.owner_id == principal.user_id,
    ]
    if principal.group_ids:
        allowed_document_ids = select(DocumentPermission.document_id).where(
            DocumentPermission.group_id.in_(principal.group_ids)
        )
        conditions.append(Document.id.in_(allowed_document_ids))
    return statement.where(or_(*conditions))
