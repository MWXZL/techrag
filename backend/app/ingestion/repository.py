from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.db.models import (
    Chunk,
    Document,
    DocumentPermission,
    IngestionStatus,
)
from backend.app.ingestion.models import ChunkDraft


@dataclass(frozen=True, slots=True)
class DocumentRecord:
    document_id: UUID
    duplicate: bool


@dataclass(frozen=True, slots=True)
class DocumentCreate:
    knowledge_base_id: UUID
    owner_id: UUID
    filename: str
    title: str
    document_type: str
    project: str | None
    version: str | None
    module: str | None
    status: str
    visibility: str
    sha256: str
    source_path: str | None
    metadata: dict[str, object]
    allowed_group_ids: list[UUID]


@dataclass(frozen=True, slots=True)
class StoredChunk:
    id: UUID
    ordinal: int
    heading_path: list[str]
    content: str
    token_count: int
    metadata: dict[str, object]


@dataclass(frozen=True, slots=True)
class StoredDocument:
    id: UUID
    knowledge_base_id: UUID
    owner_id: UUID
    title: str
    document_type: str
    project: str | None
    version: str | None
    module: str | None
    status: str
    visibility: str
    allowed_group_ids: list[UUID]
    chunks: list[StoredChunk]


class IngestionRepository(Protocol):
    async def create_document(self, data: DocumentCreate) -> DocumentRecord: ...

    async def replace_chunks(self, document_id: UUID, chunks: list[ChunkDraft]) -> list[UUID]: ...

    async def mark_succeeded(self, document_id: UUID, duration_ms: float | None = None) -> None: ...

    async def mark_failed(
        self, document_id: UUID, message: str, duration_ms: float | None = None
    ) -> None: ...

    async def mark_running(self, document_id: UUID) -> None: ...

    async def get_stored_document(self, document_id: UUID) -> StoredDocument | None: ...

    async def delete_document(self, document_id: UUID) -> None: ...


class SqlAlchemyIngestionRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def create_document(self, data: DocumentCreate) -> DocumentRecord:
        async with self._session_factory() as session, session.begin():
            existing = await session.scalar(
                select(Document).where(
                    Document.knowledge_base_id == data.knowledge_base_id,
                    Document.sha256 == data.sha256,
                )
            )
            if existing is not None and existing.ingestion_status == IngestionStatus.SUCCEEDED:
                return DocumentRecord(document_id=existing.id, duplicate=True)

            if existing is None:
                existing = await session.scalar(
                    select(Document)
                    .where(
                        Document.knowledge_base_id == data.knowledge_base_id,
                        Document.owner_id == data.owner_id,
                        Document.filename == data.filename,
                    )
                    .order_by(Document.updated_at.desc())
                )

            if existing is None:
                document = Document(
                    knowledge_base_id=data.knowledge_base_id,
                    owner_id=data.owner_id,
                    filename=data.filename,
                    title=data.title,
                    document_type=data.document_type,
                    project=data.project,
                    version=data.version,
                    module=data.module,
                    status=data.status,
                    visibility=data.visibility,
                    sha256=data.sha256,
                    source_path=data.source_path,
                    ingestion_status=IngestionStatus.RUNNING,
                    custom_metadata=data.metadata,
                )
                session.add(document)
                await session.flush()
            else:
                document = existing
                document.sha256 = data.sha256
                document.ingestion_status = IngestionStatus.RUNNING
                document.error_message = None
                document.filename = data.filename
                document.title = data.title
                document.document_type = data.document_type
                document.project = data.project
                document.version = data.version
                document.module = data.module
                document.status = data.status
                document.visibility = data.visibility
                document.source_path = data.source_path
                document.custom_metadata = data.metadata
                await session.execute(
                    delete(DocumentPermission).where(DocumentPermission.document_id == document.id)
                )

            session.add_all(
                DocumentPermission(document_id=document.id, group_id=group_id)
                for group_id in data.allowed_group_ids
            )
            return DocumentRecord(document_id=document.id, duplicate=False)

    async def replace_chunks(self, document_id: UUID, chunks: list[ChunkDraft]) -> list[UUID]:
        async with self._session_factory() as session, session.begin():
            await session.execute(delete(Chunk).where(Chunk.document_id == document_id))
            records = [
                Chunk(
                    document_id=document_id,
                    ordinal=chunk.ordinal,
                    heading_path=chunk.heading_path,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    custom_metadata=chunk.metadata,
                )
                for chunk in chunks
            ]
            session.add_all(records)
            await session.flush()
            return [record.id for record in records]

    async def mark_succeeded(self, document_id: UUID, duration_ms: float | None = None) -> None:
        await self._set_status(document_id, IngestionStatus.SUCCEEDED, None, duration_ms)

    async def mark_failed(
        self, document_id: UUID, message: str, duration_ms: float | None = None
    ) -> None:
        await self._set_status(document_id, IngestionStatus.FAILED, message[:2000], duration_ms)

    async def mark_running(self, document_id: UUID) -> None:
        await self._set_status(document_id, IngestionStatus.RUNNING, None, None)

    async def get_stored_document(self, document_id: UUID) -> StoredDocument | None:
        async with self._session_factory() as session:
            document = await session.get(Document, document_id)
            if document is None:
                return None
            chunks = list(
                await session.scalars(
                    select(Chunk)
                    .where(Chunk.document_id == document_id)
                    .order_by(Chunk.ordinal.asc())
                )
            )
            group_ids = list(
                await session.scalars(
                    select(DocumentPermission.group_id).where(
                        DocumentPermission.document_id == document_id
                    )
                )
            )
            return StoredDocument(
                id=document.id,
                knowledge_base_id=document.knowledge_base_id,
                owner_id=document.owner_id,
                title=document.title,
                document_type=document.document_type,
                project=document.project,
                version=document.version,
                module=document.module,
                status=document.status,
                visibility=document.visibility,
                allowed_group_ids=group_ids,
                chunks=[
                    StoredChunk(
                        id=chunk.id,
                        ordinal=chunk.ordinal,
                        heading_path=chunk.heading_path,
                        content=chunk.content,
                        token_count=chunk.token_count,
                        metadata=chunk.custom_metadata,
                    )
                    for chunk in chunks
                ],
            )

    async def delete_document(self, document_id: UUID) -> None:
        async with self._session_factory() as session, session.begin():
            await session.execute(delete(Document).where(Document.id == document_id))

    async def _set_status(
        self,
        document_id: UUID,
        status: IngestionStatus,
        error_message: str | None,
        duration_ms: float | None,
    ) -> None:
        async with self._session_factory() as session, session.begin():
            document = await session.get(Document, document_id, with_for_update=True)
            if document is None:
                raise RuntimeError(f"document {document_id} no longer exists")
            document.ingestion_status = status
            document.error_message = error_message
            document.ingestion_duration_ms = duration_ms
