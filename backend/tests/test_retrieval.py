from uuid import uuid4

import pytest
from qdrant_client import AsyncQdrantClient

from backend.app.embedding.base import EmbeddingPair
from backend.app.rerank.base import NoOpReranker
from backend.app.retrieval.service import RetrievalService, _deduplicate_hits
from backend.app.vectorstore.models import (
    ChunkVector,
    Principal,
    RetrievalFilters,
    SearchHit,
    SparseValues,
)
from backend.app.vectorstore.qdrant import QdrantVectorStore


class QueryEmbeddingStub:
    async def embed_documents(self, texts: list[str]) -> list[EmbeddingPair]:
        raise NotImplementedError

    async def embed_query(self, text: str) -> EmbeddingPair:
        assert text == "worker timeout"
        return EmbeddingPair(
            dense=[1.0, 0.0, 0.0, 0.0],
            sparse=SparseValues(indices=[42], values=[1.0]),
        )


@pytest.mark.asyncio
async def test_retrieval_service_applies_metadata_filter() -> None:
    client = AsyncQdrantClient(location=":memory:")
    store = QdrantVectorStore(client, collection_name="chunks", dense_vector_size=4)
    await store.ensure_collection()
    knowledge_base_id = uuid4()
    user_id = uuid4()
    document_id = uuid4()
    chunk_id = uuid4()
    await store.upsert(
        [
            ChunkVector(
                chunk_id=chunk_id,
                document_id=document_id,
                knowledge_base_id=knowledge_base_id,
                dense=[1.0, 0.0, 0.0, 0.0],
                sparse=SparseValues(indices=[42], values=[1.0]),
                payload={
                    "project": "sample",
                    "version": "2.1",
                    "module": "worker",
                    "document_type": "guide",
                    "status": "active",
                    "visibility": "public",
                    "owner_id": str(user_id),
                    "allowed_group_ids": [],
                    "title": "Worker Guide",
                    "heading_path": ["Timeout"],
                    "content": "Timeout is 30 seconds.",
                },
            )
        ]
    )
    service = RetrievalService(
        embedding_provider=QueryEmbeddingStub(),
        vector_store=store,
        reranker=NoOpReranker(),
    )

    hits, latency_ms = await service.search(
        knowledge_base_id=knowledge_base_id,
        query="worker timeout",
        principal=Principal(user_id=user_id),
        filters=RetrievalFilters(version="2.1"),
        candidate_limit=20,
        limit=8,
    )
    filtered_hits, _ = await service.search(
        knowledge_base_id=knowledge_base_id,
        query="worker timeout",
        principal=Principal(user_id=user_id),
        filters=RetrievalFilters(version="1.0"),
        candidate_limit=20,
        limit=8,
    )

    assert [hit.chunk_id for hit in hits] == [chunk_id]
    assert filtered_hits == []
    assert latency_ms >= 0
    await client.close()


def test_retrieval_deduplicates_identical_document_content() -> None:
    document_id = uuid4()
    hits = [
        SearchHit(
            chunk_id=uuid4(),
            document_id=document_id,
            score=1.0,
            retrieval_score=1.0,
            payload={"content": "Same   CONTENT"},
        ),
        SearchHit(
            chunk_id=uuid4(),
            document_id=document_id,
            score=0.8,
            retrieval_score=0.8,
            payload={"content": "same content"},
        ),
    ]

    assert _deduplicate_hits(hits) == [hits[0]]
