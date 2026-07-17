from dataclasses import dataclass, field
from time import perf_counter
from uuid import UUID

from backend.app.core.errors import AppError
from backend.app.embedding.base import EmbeddingProvider
from backend.app.ingestion.chunker import HeadingAwareChunker
from backend.app.ingestion.hashing import content_sha256
from backend.app.ingestion.models import ChunkDraft
from backend.app.ingestion.parsers import ParserRegistry
from backend.app.ingestion.repository import DocumentCreate, IngestionRepository
from backend.app.vectorstore.models import ChunkVector
from backend.app.vectorstore.qdrant import QdrantVectorStore


@dataclass(frozen=True, slots=True)
class IngestionCommand:
    knowledge_base_id: UUID
    owner_id: UUID
    filename: str
    content: bytes
    document_type: str
    project: str | None = None
    version: str | None = None
    module: str | None = None
    status: str = "active"
    visibility: str = "private"
    source_path: str | None = None
    metadata: dict[str, object] = field(default_factory=dict)
    allowed_group_ids: list[UUID] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class IngestionResult:
    document_id: UUID
    title: str
    chunk_count: int
    duplicate: bool


class IngestionPipeline:
    def __init__(
        self,
        *,
        parsers: ParserRegistry,
        chunker: HeadingAwareChunker,
        repository: IngestionRepository,
        embedding_provider: EmbeddingProvider,
        vector_store: QdrantVectorStore,
    ) -> None:
        self._parsers = parsers
        self._chunker = chunker
        self._repository = repository
        self._embedding_provider = embedding_provider
        self._vector_store = vector_store

    async def ingest(self, command: IngestionCommand) -> IngestionResult:
        started = perf_counter()
        parsed = self._parsers.parse(content=command.content, filename=command.filename)
        chunks = self._chunker.chunk(parsed)
        if not chunks:
            raise AppError(
                code="EMPTY_DOCUMENT",
                message="the document contains no indexable text",
                status_code=422,
            )

        record = await self._repository.create_document(
            DocumentCreate(
                knowledge_base_id=command.knowledge_base_id,
                owner_id=command.owner_id,
                filename=command.filename,
                title=parsed.title,
                document_type=command.document_type,
                project=command.project,
                version=command.version,
                module=command.module,
                status=command.status,
                visibility=command.visibility,
                sha256=content_sha256(command.content),
                source_path=command.source_path,
                metadata={**command.metadata, **parsed.metadata},
                allowed_group_ids=command.allowed_group_ids,
            )
        )
        if record.duplicate:
            return IngestionResult(
                document_id=record.document_id,
                title=parsed.title,
                chunk_count=len(chunks),
                duplicate=True,
            )

        vectors_replaced = False
        try:
            embeddings = await self._embedding_provider.embed_documents(
                [chunk.content for chunk in chunks]
            )
            if len(embeddings) != len(chunks):
                raise RuntimeError("embedding count does not match chunk count")
            chunk_ids = await self._repository.replace_chunks(record.document_id, chunks)
            await self._vector_store.ensure_collection()
            await self._vector_store.delete_document(record.document_id)
            vectors_replaced = True
            await self._vector_store.upsert(
                [
                    ChunkVector(
                        chunk_id=chunk_id,
                        document_id=record.document_id,
                        knowledge_base_id=command.knowledge_base_id,
                        dense=embedding.dense,
                        sparse=embedding.sparse,
                        payload=self._payload(command, parsed.title, chunk),
                    )
                    for chunk_id, chunk, embedding in zip(
                        chunk_ids, chunks, embeddings, strict=True
                    )
                ]
            )
            await self._repository.mark_succeeded(
                record.document_id, round((perf_counter() - started) * 1000, 2)
            )
        except Exception as error:
            if vectors_replaced:
                try:
                    await self._vector_store.delete_document(record.document_id)
                except Exception as cleanup_error:
                    error.add_note(f"vector cleanup failed: {cleanup_error}")
            try:
                await self._repository.mark_failed(
                    record.document_id,
                    str(error),
                    round((perf_counter() - started) * 1000, 2),
                )
            except Exception as status_error:
                error.add_note(f"failed to persist ingestion status: {status_error}")
            raise

        return IngestionResult(
            document_id=record.document_id,
            title=parsed.title,
            chunk_count=len(chunks),
            duplicate=False,
        )

    async def reindex(self, document_id: UUID) -> IngestionResult:
        started = perf_counter()
        document = await self._repository.get_stored_document(document_id)
        if document is None:
            raise AppError(
                code="DOCUMENT_NOT_FOUND",
                message="document does not exist",
                status_code=404,
            )
        if not document.chunks:
            raise AppError(
                code="EMPTY_DOCUMENT",
                message="the document has no stored chunks to reindex",
                status_code=422,
            )
        await self._repository.mark_running(document_id)
        try:
            embeddings = await self._embedding_provider.embed_documents(
                [chunk.content for chunk in document.chunks]
            )
            if len(embeddings) != len(document.chunks):
                raise RuntimeError("embedding count does not match chunk count")
            await self._vector_store.ensure_collection()
            await self._vector_store.delete_document(document_id)
            await self._vector_store.upsert(
                [
                    ChunkVector(
                        chunk_id=chunk.id,
                        document_id=document.id,
                        knowledge_base_id=document.knowledge_base_id,
                        dense=embedding.dense,
                        sparse=embedding.sparse,
                        payload={
                            "title": document.title,
                            "heading_path": chunk.heading_path,
                            "content": chunk.content,
                            "ordinal": chunk.ordinal,
                            "document_type": document.document_type,
                            "project": document.project,
                            "version": document.version,
                            "module": document.module,
                            "status": document.status,
                            "visibility": document.visibility,
                            "owner_id": str(document.owner_id),
                            "allowed_group_ids": [str(item) for item in document.allowed_group_ids],
                            **chunk.metadata,
                        },
                    )
                    for chunk, embedding in zip(document.chunks, embeddings, strict=True)
                ]
            )
            await self._repository.mark_succeeded(
                document_id, round((perf_counter() - started) * 1000, 2)
            )
        except Exception as error:
            await self._repository.mark_failed(
                document_id,
                str(error),
                round((perf_counter() - started) * 1000, 2),
            )
            raise
        return IngestionResult(
            document_id=document.id,
            title=document.title,
            chunk_count=len(document.chunks),
            duplicate=False,
        )

    async def delete(self, document_id: UUID) -> None:
        await self._vector_store.delete_document(document_id)
        await self._repository.delete_document(document_id)

    @staticmethod
    def _payload(
        command: IngestionCommand,
        title: str,
        chunk: ChunkDraft,
    ) -> dict[str, object]:
        return {
            "title": title,
            "heading_path": chunk.heading_path,
            "content": chunk.content,
            "ordinal": chunk.ordinal,
            "document_type": command.document_type,
            "project": command.project,
            "version": command.version,
            "module": command.module,
            "status": command.status,
            "visibility": command.visibility,
            "owner_id": str(command.owner_id),
            "allowed_group_ids": [str(item) for item in command.allowed_group_ids],
            **chunk.metadata,
        }
