from typing import Annotated, Any

from fastapi import APIRouter, Depends

from backend.app.core.security import get_current_principal
from backend.app.retrieval.factory import get_retrieval_service
from backend.app.retrieval.service import RetrievalService
from backend.app.schemas.retrieval import (
    RetrievalHitResponse,
    RetrievalRequest,
    RetrievalResponse,
)
from backend.app.vectorstore.models import Principal, RetrievalFilters, SearchHit

router = APIRouter(prefix="/api/v1/retrieval", tags=["retrieval"])


@router.post("/search", response_model=RetrievalResponse)
async def search(
    body: RetrievalRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[RetrievalService, Depends(get_retrieval_service)],
) -> RetrievalResponse:
    hits, latency_ms = await service.search(
        knowledge_base_id=body.knowledge_base_id,
        query=body.query,
        principal=principal,
        filters=RetrievalFilters(**body.filters.model_dump()),
        candidate_limit=body.candidate_limit,
        limit=body.top_k,
        mode=body.mode,
        score_threshold=body.score_threshold,
        capture_stages=True,
    )
    return RetrievalResponse(
        query=body.query,
        hits=[_hit_response(hit) for hit in hits],
        latency_ms=latency_ms,
    )


def _hit_response(hit: SearchHit) -> RetrievalHitResponse:
    payload: dict[str, Any] = dict(hit.payload)
    return RetrievalHitResponse(
        chunk_id=hit.chunk_id,
        document_id=hit.document_id,
        score=hit.score,
        retrieval_score=hit.retrieval_score,
        rerank_score=hit.rerank_score,
        title=str(payload.pop("title", "")),
        heading_path=list(payload.pop("heading_path", [])),
        content=str(payload.pop("content", "")),
        metadata=payload,
    )
