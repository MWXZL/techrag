from collections.abc import Sequence
from uuid import UUID

from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models

from backend.app.vectorstore.models import (
    ChunkVector,
    Principal,
    RetrievalFilters,
    SearchHit,
    SparseValues,
)

DENSE_VECTOR_NAME = "dense"
SPARSE_VECTOR_NAME = "sparse"


class QdrantVectorStore:
    def __init__(
        self,
        client: AsyncQdrantClient,
        *,
        collection_name: str,
        dense_vector_size: int,
    ) -> None:
        self._client = client
        self._collection_name = collection_name
        self._dense_vector_size = dense_vector_size

    async def ensure_collection(self) -> None:
        if await self._client.collection_exists(self._collection_name):
            return
        await self._client.create_collection(
            collection_name=self._collection_name,
            vectors_config={
                DENSE_VECTOR_NAME: models.VectorParams(
                    size=self._dense_vector_size,
                    distance=models.Distance.COSINE,
                )
            },
            sparse_vectors_config={
                SPARSE_VECTOR_NAME: models.SparseVectorParams(
                    index=models.SparseIndexParams(on_disk=False)
                )
            },
        )

    async def upsert(self, chunks: Sequence[ChunkVector]) -> None:
        if not chunks:
            return
        points = [self._to_point(chunk) for chunk in chunks]
        await self._client.upsert(
            collection_name=self._collection_name,
            points=points,
            wait=True,
        )

    async def hybrid_search(
        self,
        *,
        knowledge_base_id: UUID,
        dense: list[float],
        sparse: SparseValues,
        principal: Principal,
        filters: RetrievalFilters | None = None,
        candidate_limit: int = 20,
        limit: int = 8,
    ) -> list[SearchHit]:
        query_filter = build_query_filter(
            knowledge_base_id=knowledge_base_id,
            principal=principal,
            filters=filters or RetrievalFilters(),
        )
        response = await self._client.query_points(
            collection_name=self._collection_name,
            prefetch=[
                models.Prefetch(
                    query=dense,
                    using=DENSE_VECTOR_NAME,
                    filter=query_filter,
                    limit=candidate_limit,
                ),
                models.Prefetch(
                    query=models.SparseVector(
                        indices=sparse.indices,
                        values=sparse.values,
                    ),
                    using=SPARSE_VECTOR_NAME,
                    filter=query_filter,
                    limit=candidate_limit,
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
            with_payload=True,
        )
        return [self._to_search_hit(point) for point in response.points]

    async def dense_search(
        self,
        *,
        knowledge_base_id: UUID,
        dense: list[float],
        principal: Principal,
        filters: RetrievalFilters | None = None,
        limit: int = 20,
    ) -> list[SearchHit]:
        query_filter = build_query_filter(
            knowledge_base_id=knowledge_base_id,
            principal=principal,
            filters=filters or RetrievalFilters(),
        )
        response = await self._client.query_points(
            collection_name=self._collection_name,
            query=dense,
            using=DENSE_VECTOR_NAME,
            query_filter=query_filter,
            limit=limit,
            with_payload=True,
        )
        return [self._to_search_hit(point) for point in response.points]

    async def sparse_search(
        self,
        *,
        knowledge_base_id: UUID,
        sparse: SparseValues,
        principal: Principal,
        filters: RetrievalFilters | None = None,
        limit: int = 20,
    ) -> list[SearchHit]:
        query_filter = build_query_filter(
            knowledge_base_id=knowledge_base_id,
            principal=principal,
            filters=filters or RetrievalFilters(),
        )
        response = await self._client.query_points(
            collection_name=self._collection_name,
            query=models.SparseVector(indices=sparse.indices, values=sparse.values),
            using=SPARSE_VECTOR_NAME,
            query_filter=query_filter,
            limit=limit,
            with_payload=True,
        )
        return [self._to_search_hit(point) for point in response.points]

    async def delete_document(self, document_id: UUID) -> None:
        if not await self._client.collection_exists(self._collection_name):
            return
        await self._client.delete(
            collection_name=self._collection_name,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[_match("document_id", str(document_id))],
                )
            ),
            wait=True,
        )

    async def expand_adjacent(
        self,
        hits: list[SearchHit],
        *,
        radius: int = 1,
        max_total: int = 12,
    ) -> list[SearchHit]:
        expanded = list(hits)
        seen = {hit.chunk_id for hit in hits}
        for hit in hits:
            if len(expanded) >= max_total:
                break
            ordinal = hit.payload.get("ordinal")
            if not isinstance(ordinal, int):
                continue
            ordinals = [
                value for value in range(ordinal - radius, ordinal + radius + 1) if value >= 0
            ]
            records, _ = await self._client.scroll(
                collection_name=self._collection_name,
                scroll_filter=models.Filter(
                    must=[
                        _match("document_id", str(hit.document_id)),
                        models.FieldCondition(
                            key="ordinal",
                            match=models.MatchAny(any=ordinals),
                        ),
                    ]
                ),
                limit=len(ordinals),
                with_payload=True,
                with_vectors=False,
            )
            for record in sorted(
                records, key=lambda item: int((item.payload or {}).get("ordinal", 0))
            ):
                payload = dict(record.payload or {})
                chunk_id = UUID(str(payload["chunk_id"]))
                if chunk_id in seen:
                    continue
                payload["adjacent_to"] = str(hit.chunk_id)
                expanded.append(
                    SearchHit(
                        chunk_id=chunk_id,
                        document_id=UUID(str(payload["document_id"])),
                        score=hit.score,
                        retrieval_score=hit.retrieval_score,
                        payload=payload,
                    )
                )
                seen.add(chunk_id)
                if len(expanded) >= max_total:
                    break
        return expanded

    def _to_point(self, chunk: ChunkVector) -> models.PointStruct:
        if len(chunk.dense) != self._dense_vector_size:
            raise ValueError(
                f"dense vector has size {len(chunk.dense)}; expected {self._dense_vector_size}"
            )
        payload = {
            **chunk.payload,
            "chunk_id": str(chunk.chunk_id),
            "document_id": str(chunk.document_id),
            "knowledge_base_id": str(chunk.knowledge_base_id),
        }
        return models.PointStruct(
            id=str(chunk.chunk_id),
            vector={
                DENSE_VECTOR_NAME: chunk.dense,
                SPARSE_VECTOR_NAME: models.SparseVector(
                    indices=chunk.sparse.indices,
                    values=chunk.sparse.values,
                ),
            },
            payload=payload,
        )

    @staticmethod
    def _to_search_hit(point: models.ScoredPoint) -> SearchHit:
        payload = point.payload or {}
        return SearchHit(
            chunk_id=UUID(str(payload["chunk_id"])),
            document_id=UUID(str(payload["document_id"])),
            score=point.score,
            retrieval_score=point.score,
            payload=payload,
        )


def build_query_filter(
    *,
    knowledge_base_id: UUID,
    principal: Principal,
    filters: RetrievalFilters,
) -> models.Filter:
    must: list[models.Condition] = [
        _match("knowledge_base_id", str(knowledge_base_id)),
    ]
    for key in ("project", "version", "module", "document_type", "status"):
        value = getattr(filters, key)
        if value is not None:
            must.append(_match(key, value))

    if principal.role == "admin":
        return models.Filter(must=must)

    acl_conditions: list[models.Condition] = [
        _match("visibility", "public"),
        _match("owner_id", str(principal.user_id)),
    ]
    if principal.group_ids:
        acl_conditions.append(
            models.FieldCondition(
                key="allowed_group_ids",
                match=models.MatchAny(any=[str(group_id) for group_id in principal.group_ids]),
            )
        )
    return models.Filter(
        must=must,
        min_should=models.MinShould(conditions=acl_conditions, min_count=1),
    )


def _match(key: str, value: str) -> models.FieldCondition:
    return models.FieldCondition(key=key, match=models.MatchValue(value=value))
