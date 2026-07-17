import asyncio
from time import perf_counter
from typing import Literal
from uuid import UUID

from backend.app.embedding.base import EmbeddingPair, EmbeddingProvider
from backend.app.rerank.base import Reranker
from backend.app.vectorstore.models import Principal, RetrievalFilters, SearchHit
from backend.app.vectorstore.qdrant import QdrantVectorStore


class RetrievalService:
    def __init__(
        self,
        *,
        embedding_provider: EmbeddingProvider,
        vector_store: QdrantVectorStore,
        reranker: Reranker,
    ) -> None:
        self._embedding_provider = embedding_provider
        self._vector_store = vector_store
        self._reranker = reranker

    async def search(
        self,
        *,
        knowledge_base_id: UUID,
        query: str,
        principal: Principal,
        filters: RetrievalFilters,
        candidate_limit: int,
        limit: int,
        mode: Literal["dense", "hybrid", "hybrid_rerank"] = "hybrid_rerank",
        score_threshold: float | None = None,
        expand_adjacent: bool = False,
        capture_stages: bool = False,
    ) -> tuple[list[SearchHit], float]:
        started = perf_counter()
        embedding = await self._embedding_provider.embed_query(query)
        if mode == "dense":
            hits = await self._vector_store.dense_search(
                knowledge_base_id=knowledge_base_id,
                dense=embedding.dense,
                principal=principal,
                filters=filters,
                limit=limit,
            )
            if capture_stages:
                _annotate_stages(hits, hits, [])
        else:
            candidates = await self._vector_store.hybrid_search(
                knowledge_base_id=knowledge_base_id,
                dense=embedding.dense,
                sparse=embedding.sparse,
                principal=principal,
                filters=filters,
                candidate_limit=candidate_limit,
                limit=candidate_limit if mode == "hybrid_rerank" else limit,
            )
            hits = (
                await self._reranker.rerank(query=query, hits=candidates, limit=limit)
                if mode == "hybrid_rerank"
                else candidates[:limit]
            )
            if capture_stages:
                dense_hits, sparse_hits = await _stage_searches(
                    self._vector_store,
                    knowledge_base_id=knowledge_base_id,
                    embedding=embedding,
                    principal=principal,
                    filters=filters,
                    limit=candidate_limit,
                )
                _annotate_stages(hits, dense_hits, sparse_hits)
        hits = _deduplicate_hits(hits)
        if score_threshold is not None:
            hits = [hit for hit in hits if _effective_score(hit) >= score_threshold]
        if expand_adjacent and hits:
            hits = await self._vector_store.expand_adjacent(
                hits,
                max_total=min(12, max(limit, limit * 2)),
            )
        latency_ms = round((perf_counter() - started) * 1000, 2)
        return hits, latency_ms


def _effective_score(hit: SearchHit) -> float:
    if hit.rerank_score is not None:
        return hit.rerank_score
    if hit.retrieval_score is not None:
        return hit.retrieval_score
    return hit.score


def _deduplicate_hits(hits: list[SearchHit]) -> list[SearchHit]:
    deduplicated: list[SearchHit] = []
    fingerprints: set[str] = set()
    for hit in hits:
        content = " ".join(str(hit.payload.get("content", "")).lower().split())
        fingerprint = f"{hit.document_id}:{content}"
        if fingerprint in fingerprints:
            continue
        fingerprints.add(fingerprint)
        deduplicated.append(hit)
    return deduplicated


async def _stage_searches(
    vector_store: QdrantVectorStore,
    *,
    knowledge_base_id: UUID,
    embedding: EmbeddingPair,
    principal: Principal,
    filters: RetrievalFilters,
    limit: int,
) -> tuple[list[SearchHit], list[SearchHit]]:
    dense_hits, sparse_hits = await asyncio.gather(
        vector_store.dense_search(
            knowledge_base_id=knowledge_base_id,
            dense=embedding.dense,
            principal=principal,
            filters=filters,
            limit=limit,
        ),
        vector_store.sparse_search(
            knowledge_base_id=knowledge_base_id,
            sparse=embedding.sparse,
            principal=principal,
            filters=filters,
            limit=limit,
        ),
    )
    return dense_hits, sparse_hits


def _annotate_stages(
    final_hits: list[SearchHit],
    dense_hits: list[SearchHit],
    sparse_hits: list[SearchHit],
) -> None:
    dense = {hit.chunk_id: (rank, hit.score) for rank, hit in enumerate(dense_hits, start=1)}
    sparse = {hit.chunk_id: (rank, hit.score) for rank, hit in enumerate(sparse_hits, start=1)}
    for rank, hit in enumerate(final_hits, start=1):
        dense_stage = dense.get(hit.chunk_id)
        sparse_stage = sparse.get(hit.chunk_id)
        hit.payload["retrieval_stages"] = {
            "dense_rank": dense_stage[0] if dense_stage else None,
            "dense_score": dense_stage[1] if dense_stage else None,
            "sparse_rank": sparse_stage[0] if sparse_stage else None,
            "sparse_score": sparse_stage[1] if sparse_stage else None,
            "fused_rank": rank,
            "rrf_score": hit.retrieval_score,
            "rerank_score": hit.rerank_score,
        }
