from dataclasses import dataclass, field
from uuid import UUID, uuid4

import pytest
from qdrant_client import AsyncQdrantClient

from backend.app.embedding.base import EmbeddingPair
from backend.app.ingestion.chunker import HeadingAwareChunker
from backend.app.ingestion.parsers import ParserRegistry
from backend.app.ingestion.pipeline import IngestionCommand, IngestionPipeline
from backend.app.ingestion.repository import (
    DocumentCreate,
    DocumentRecord,
    StoredChunk,
    StoredDocument,
)
from backend.app.vectorstore.models import Principal, SparseValues
from backend.app.vectorstore.qdrant import QdrantVectorStore


@dataclass
class RepositoryStub:
    document_id: UUID = field(default_factory=uuid4)
    created: DocumentCreate | None = None
    status: str | None = None
    chunks: list[object] = field(default_factory=list)
    chunk_ids: list[UUID] = field(default_factory=list)
    deleted: bool = False

    async def create_document(self, data: DocumentCreate) -> DocumentRecord:
        self.created = data
        return DocumentRecord(document_id=self.document_id, duplicate=False)

    async def replace_chunks(self, document_id: UUID, chunks: list[object]) -> list[UUID]:
        assert document_id == self.document_id
        self.chunks = chunks
        self.chunk_ids = [uuid4() for _ in chunks]
        return self.chunk_ids

    async def mark_succeeded(self, document_id: UUID, duration_ms: float | None = None) -> None:
        assert document_id == self.document_id
        assert duration_ms is None or duration_ms >= 0
        self.status = "succeeded"

    async def mark_failed(
        self, document_id: UUID, message: str, duration_ms: float | None = None
    ) -> None:
        assert document_id == self.document_id
        assert duration_ms is None or duration_ms >= 0
        self.status = f"failed: {message}"

    async def mark_running(self, document_id: UUID) -> None:
        assert document_id == self.document_id
        self.status = "running"

    async def get_stored_document(self, document_id: UUID) -> StoredDocument | None:
        assert document_id == self.document_id
        assert self.created is not None
        return StoredDocument(
            id=document_id,
            knowledge_base_id=self.created.knowledge_base_id,
            owner_id=self.created.owner_id,
            title=self.created.title,
            document_type=self.created.document_type,
            project=self.created.project,
            version=self.created.version,
            module=self.created.module,
            status="active",
            visibility=self.created.visibility,
            allowed_group_ids=self.created.allowed_group_ids,
            chunks=[
                StoredChunk(
                    id=chunk_id,
                    ordinal=chunk.ordinal,
                    heading_path=chunk.heading_path,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    metadata=chunk.metadata,
                )
                for chunk_id, chunk in zip(self.chunk_ids, self.chunks, strict=True)
            ],
        )

    async def delete_document(self, document_id: UUID) -> None:
        assert document_id == self.document_id
        self.deleted = True


class EmbeddingStub:
    async def embed_documents(self, texts: list[str]) -> list[EmbeddingPair]:
        return [
            EmbeddingPair(
                dense=[1.0, float(index), 0.0, 0.0],
                sparse=SparseValues(indices=[index + 1], values=[1.0]),
            )
            for index, _ in enumerate(texts)
        ]

    async def embed_query(self, text: str) -> EmbeddingPair:
        return EmbeddingPair(
            dense=[1.0, 0.0, 0.0, 0.0],
            sparse=SparseValues(indices=[1], values=[1.0]),
        )


@pytest.mark.asyncio
async def test_pipeline_persists_chunks_and_indexes_them_in_qdrant() -> None:
    client = AsyncQdrantClient(location=":memory:")
    vector_store = QdrantVectorStore(client, collection_name="chunks", dense_vector_size=4)
    repository = RepositoryStub()
    pipeline = IngestionPipeline(
        parsers=ParserRegistry(),
        chunker=HeadingAwareChunker(target_tokens=20, max_tokens=30, overlap_tokens=5),
        repository=repository,
        embedding_provider=EmbeddingStub(),
        vector_store=vector_store,
    )
    knowledge_base_id = uuid4()
    owner_id = uuid4()
    result = await pipeline.ingest(
        IngestionCommand(
            knowledge_base_id=knowledge_base_id,
            owner_id=owner_id,
            filename="guide.md",
            content=b"# Guide\n\nWorker timeout is 30 seconds.",
            document_type="guide",
            version="2.1",
            visibility="private",
        )
    )

    assert result.chunk_count == 1
    assert repository.status == "succeeded"
    assert repository.created is not None
    assert repository.created.title == "Guide"

    hits = await vector_store.hybrid_search(
        knowledge_base_id=knowledge_base_id,
        dense=[1.0, 0.0, 0.0, 0.0],
        sparse=SparseValues(indices=[1], values=[1.0]),
        principal=Principal(user_id=owner_id),
    )
    assert len(hits) == 1
    assert hits[0].payload["version"] == "2.1"
    assert hits[0].payload["content"] == "Worker timeout is 30 seconds."
    await client.close()


@pytest.mark.asyncio
async def test_reindex_and_delete_keep_vector_store_consistent() -> None:
    client = AsyncQdrantClient(location=":memory:")
    vector_store = QdrantVectorStore(client, collection_name="chunks", dense_vector_size=4)
    repository = RepositoryStub()
    pipeline = IngestionPipeline(
        parsers=ParserRegistry(),
        chunker=HeadingAwareChunker(target_tokens=20, max_tokens=30, overlap_tokens=5),
        repository=repository,
        embedding_provider=EmbeddingStub(),
        vector_store=vector_store,
    )
    knowledge_base_id = uuid4()
    owner_id = uuid4()
    await pipeline.ingest(
        IngestionCommand(
            knowledge_base_id=knowledge_base_id,
            owner_id=owner_id,
            filename="guide.md",
            content=b"# Guide\n\nReindex this content.",
            document_type="guide",
        )
    )

    result = await pipeline.reindex(repository.document_id)
    assert result.chunk_count == 1
    assert repository.status == "succeeded"

    await pipeline.delete(repository.document_id)
    assert repository.deleted is True
    hits = await vector_store.dense_search(
        knowledge_base_id=knowledge_base_id,
        dense=[1.0, 0.0, 0.0, 0.0],
        principal=Principal(user_id=owner_id),
    )
    assert hits == []
    await client.close()
