from uuid import UUID, uuid4

import pytest
from qdrant_client import AsyncQdrantClient

from backend.app.vectorstore.models import ChunkVector, Principal, RetrievalFilters, SparseValues
from backend.app.vectorstore.qdrant import QdrantVectorStore


def _chunk(
    *,
    knowledge_base_id: UUID,
    document_id: UUID,
    dense: list[float],
    sparse_index: int,
    visibility: str,
    owner_id: UUID,
    allowed_group_ids: list[UUID] | None = None,
    version: str = "2.1",
    ordinal: int = 0,
) -> ChunkVector:
    return ChunkVector(
        chunk_id=uuid4(),
        document_id=document_id,
        knowledge_base_id=knowledge_base_id,
        dense=dense,
        sparse=SparseValues(indices=[sparse_index], values=[1.0]),
        payload={
            "project": "sample",
            "version": version,
            "module": "worker",
            "document_type": "guide",
            "status": "active",
            "visibility": visibility,
            "owner_id": str(owner_id),
            "allowed_group_ids": [str(item) for item in allowed_group_ids or []],
            "content": f"document {document_id}",
            "ordinal": ordinal,
        },
    )


@pytest.mark.asyncio
async def test_hybrid_search_uses_qdrant_and_enforces_acl() -> None:
    client = AsyncQdrantClient(location=":memory:")
    store = QdrantVectorStore(client, collection_name="chunks", dense_vector_size=4)
    await store.ensure_collection()

    knowledge_base_id = uuid4()
    alice_id = uuid4()
    bob_id = uuid4()
    team_id = uuid4()
    public_document_id = uuid4()
    private_document_id = uuid4()
    group_document_id = uuid4()
    chunks = [
        _chunk(
            knowledge_base_id=knowledge_base_id,
            document_id=public_document_id,
            dense=[1.0, 0.0, 0.0, 0.0],
            sparse_index=1,
            visibility="public",
            owner_id=bob_id,
        ),
        _chunk(
            knowledge_base_id=knowledge_base_id,
            document_id=private_document_id,
            dense=[1.0, 0.0, 0.0, 0.0],
            sparse_index=1,
            visibility="private",
            owner_id=bob_id,
        ),
        _chunk(
            knowledge_base_id=knowledge_base_id,
            document_id=group_document_id,
            dense=[1.0, 0.0, 0.0, 0.0],
            sparse_index=1,
            visibility="group",
            owner_id=bob_id,
            allowed_group_ids=[team_id],
        ),
    ]
    await store.upsert(chunks)

    hits = await store.hybrid_search(
        knowledge_base_id=knowledge_base_id,
        dense=[1.0, 0.0, 0.0, 0.0],
        sparse=SparseValues(indices=[1], values=[1.0]),
        principal=Principal(user_id=alice_id, group_ids=[team_id]),
        filters=RetrievalFilters(version="2.1"),
    )

    document_ids = {hit.document_id for hit in hits}
    assert public_document_id in document_ids
    assert group_document_id in document_ids
    assert private_document_id not in document_ids
    await client.close()


@pytest.mark.asyncio
async def test_admin_can_retrieve_private_vectors_and_delete_document() -> None:
    client = AsyncQdrantClient(location=":memory:")
    store = QdrantVectorStore(client, collection_name="chunks", dense_vector_size=4)
    await store.ensure_collection()

    knowledge_base_id = uuid4()
    owner_id = uuid4()
    document_id = uuid4()
    await store.upsert(
        [
            _chunk(
                knowledge_base_id=knowledge_base_id,
                document_id=document_id,
                dense=[0.0, 1.0, 0.0, 0.0],
                sparse_index=2,
                visibility="private",
                owner_id=owner_id,
            )
        ]
    )

    principal = Principal(user_id=uuid4(), role="admin")
    hits = await store.hybrid_search(
        knowledge_base_id=knowledge_base_id,
        dense=[0.0, 1.0, 0.0, 0.0],
        sparse=SparseValues(indices=[2], values=[1.0]),
        principal=principal,
    )
    assert [hit.document_id for hit in hits] == [document_id]

    await store.delete_document(document_id)
    hits_after_delete = await store.hybrid_search(
        knowledge_base_id=knowledge_base_id,
        dense=[0.0, 1.0, 0.0, 0.0],
        sparse=SparseValues(indices=[2], values=[1.0]),
        principal=principal,
    )
    assert hits_after_delete == []
    await client.close()


@pytest.mark.asyncio
async def test_adjacent_expansion_adds_neighbor_without_duplicates() -> None:
    client = AsyncQdrantClient(location=":memory:")
    store = QdrantVectorStore(client, collection_name="chunks", dense_vector_size=4)
    await store.ensure_collection()
    knowledge_base_id = uuid4()
    document_id = uuid4()
    owner_id = uuid4()
    chunks = [
        _chunk(
            knowledge_base_id=knowledge_base_id,
            document_id=document_id,
            dense=[1.0, 0.0, 0.0, 0.0],
            sparse_index=1,
            visibility="public",
            owner_id=owner_id,
            ordinal=ordinal,
        )
        for ordinal in range(2)
    ]
    await store.upsert(chunks)
    hits = await store.dense_search(
        knowledge_base_id=knowledge_base_id,
        dense=[1.0, 0.0, 0.0, 0.0],
        principal=Principal(user_id=owner_id),
        limit=1,
    )

    expanded = await store.expand_adjacent(hits)

    assert {hit.chunk_id for hit in expanded} == {chunk.chunk_id for chunk in chunks}
    assert len(expanded) == 2
    await client.close()


def test_upsert_rejects_wrong_dense_vector_size() -> None:
    client = AsyncQdrantClient(location=":memory:")
    store = QdrantVectorStore(client, collection_name="chunks", dense_vector_size=4)
    chunk = _chunk(
        knowledge_base_id=uuid4(),
        document_id=uuid4(),
        dense=[1.0, 0.0],
        sparse_index=1,
        visibility="public",
        owner_id=uuid4(),
    )

    with pytest.raises(ValueError, match="dense vector has size 2; expected 4"):
        store._to_point(chunk)
