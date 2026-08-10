"""LangGraph 版 RAG 服务：保持与主线 RagService.answer 相同的接口。"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from backend.app.core.errors import AppError
from backend.app.rag.models import RagResult
from backend.app.vectorstore.models import Principal, RetrievalFilters
from backend.langchain_app.rag.graph import RagDeps, RagState, build_rag_graph, build_rag_result

__all__ = ["LangGraphRagService"]


@dataclass
class LangGraphRagService:
    deps: RagDeps
    max_context_chars: int = 24000
    max_context_chunks: int = 8

    def __post_init__(self) -> None:
        self._compiled = build_rag_graph(
            self.deps,
            max_context_chars=self.max_context_chars,
            max_context_chunks=self.max_context_chunks,
        )

    async def answer(
        self,
        *,
        knowledge_base_id: UUID,
        query: str,
        principal: Principal,
        filters: RetrievalFilters,
        candidate_limit: int = 20,
        top_k: int = 6,
        score_threshold: float | None = None,
        history: list[tuple[str, str]] | None = None,
    ) -> RagResult:
        initial: RagState = {
            "kb_id": knowledge_base_id,
            "query": query,
            "principal": principal,
            "filters": filters,
            "candidate_limit": candidate_limit,
            "top_k": top_k,
            "score_threshold": score_threshold,
            "history": history or [],
            "max_context_chars": self.max_context_chars,
            "max_context_chunks": self.max_context_chunks,
            "rewritten_query": query,
            "hits": [],
            "selected": [],
            "evidence": "",
            "answer": "",
            "citations": [],
            "abstained": False,
            "retrieval_latency_ms": 0.0,
            "prompt_attempts": [],
            "token_usage": {},
            "generation_latency_ms": 0.0,
            "first_token_latency_ms": None,
        }
        try:
            final = await self._compiled.ainvoke(initial)
        except AppError as error:
            _attach_failure_metadata(error, initial)
            raise
        return build_rag_result(final, query)


def _attach_failure_metadata(error: AppError, state: RagState) -> None:
    """把检索/改写上下文挂到 AppError 上，供 trace 层复用（与主线一致）。"""
    error.trace_retrieval_hits = [_trace(hit) for hit in state.get("selected", [])]
    error.trace_retrieval_latency_ms = state.get("retrieval_latency_ms")
    error.trace_rewritten_query = state.get("rewritten_query") or None
    error.trace_prompt = {"attempts": state.get("prompt_attempts", [])}
    error.trace_token_usage = state.get("token_usage", {})
    error.trace_generation_latency_ms = state.get("generation_latency_ms") or None
    error.trace_first_token_latency_ms = state.get("first_token_latency_ms")


def _trace(hit) -> dict[str, object]:
    return {
        "chunk_id": str(hit.chunk_id),
        "document_id": str(hit.document_id),
        "retrieval_score": hit.retrieval_score,
        "rerank_score": hit.rerank_score,
        "title": str(hit.payload.get("title", "")),
        "heading_path": [str(v) for v in hit.payload.get("heading_path", [])],
        "content": str(hit.payload.get("content", "")),
        "retrieval_stages": hit.payload.get("retrieval_stages", {}),
    }

