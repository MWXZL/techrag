"""LangGraph 版 RAG 主流程。

用 StateGraph 表达 RAG 的流程态：查询改写 -> 检索 -> 证据预算 -> 生成 ->
引用校验（条件分支）-> 一次修复 -> 二次校验（失败则上报）。检索与 LLM 复用
现有领域层（ACL/混合检索/引用约束），LangGraph 负责编排与分支。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph

from backend.app.core.errors import AppError
from backend.app.llm.base import LLMClient, generation_result
from backend.app.rag.models import Citation, RagResult
from backend.app.rag.service import (
    REFUSAL_ANSWER,
    SYSTEM_PROMPT,
    _build_evidence,
    _build_history,
    _citation,
    _citation_repair_prompt,
    _merge_token_usage,
    _rewrite_query,
    _select_context_hits,
    _trace_hit,
    _valid_citation_ids,
)
from backend.app.retrieval.service import RetrievalService
from backend.app.vectorstore.models import Principal, RetrievalFilters, SearchHit

__all__ = ["RagState", "RagDeps", "build_rag_graph"]


class RagState(TypedDict):
    kb_id: UUID
    query: str
    principal: Principal
    filters: RetrievalFilters
    candidate_limit: int
    top_k: int
    score_threshold: float | None
    history: list[tuple[str, str]]
    max_context_chars: int
    max_context_chunks: int

    rewritten_query: str
    hits: list[SearchHit]
    selected: list[SearchHit]
    evidence: str
    answer: str
    citations: list[Citation]
    abstained: bool
    retrieval_latency_ms: float
    prompt_attempts: list[dict[str, str]]
    token_usage: dict[str, int]
    generation_latency_ms: float
    first_token_latency_ms: float | None


@dataclass(frozen=True)
class RagDeps:
    retrieval_service: RetrievalService
    llm_client: LLMClient


def build_rag_graph(
    deps: RagDeps,
    *,
    max_context_chars: int = 24000,
    max_context_chunks: int = 8,
):
    """构建并编译 RAG StateGraph。"""
    graph = StateGraph(RagState)

    def rewrite_query(state: RagState) -> dict:
        rewritten = _rewrite_query(state["query"], state.get("history") or [])
        return {"rewritten_query": rewritten}

    async def retrieve(state: RagState) -> dict:
        hits, latency_ms = await deps.retrieval_service.search(
            knowledge_base_id=state["kb_id"],
            query=state["rewritten_query"],
            principal=state["principal"],
            filters=state["filters"],
            candidate_limit=state["candidate_limit"],
            limit=state["top_k"],
            score_threshold=state["score_threshold"],
            expand_adjacent=True,
            capture_stages=True,
        )
        return {"hits": hits, "retrieval_latency_ms": latency_ms}

    def select_context(state: RagState) -> dict:
        hits = state["hits"]
        if not hits:
            return {"selected": [], "evidence": "", "abstained": True, "answer": REFUSAL_ANSWER}
        selected = _select_context_hits(
            hits,
            max_chars=max_context_chars,
            max_chunks=max_context_chunks,
        )
        return {
            "selected": selected,
            "evidence": _build_evidence(selected),
            "abstained": False,
        }

    async def generate(state: RagState) -> dict:
        evidence = state["evidence"]
        conversation = _build_history(state.get("history") or [])
        user_prompt = (
            f"对话上下文：\n{conversation}\n\n问题：\n{state['query']}\n\n证据：\n{evidence}"
        )
        generation = generation_result(
            await deps.llm_client.generate(system_prompt=SYSTEM_PROMPT, user_prompt=user_prompt)
        )
        citation_ids = _valid_citation_ids(generation.content, len(state["selected"]))
        return {
            "answer": generation.content,
            "citations": [_citation(i, state["selected"][i - 1]) for i in citation_ids],
            "abstained": False,
            "prompt_attempts": [
                {"purpose": "answer", "system": SYSTEM_PROMPT, "user": user_prompt}
            ],
            "token_usage": generation.token_usage,
            "generation_latency_ms": generation.total_latency_ms or 0,
            "first_token_latency_ms": generation.first_token_latency_ms,
        }

    async def repair_citations(state: RagState) -> dict:
        repair_prompt = _citation_repair_prompt(
            state["answer"], state["evidence"], state["query"]
        )
        repair = generation_result(
            await deps.llm_client.generate(system_prompt=SYSTEM_PROMPT, user_prompt=repair_prompt)
        )
        citation_ids = _valid_citation_ids(repair.content, len(state["selected"]))
        merged = _merge_token_usage(state.get("token_usage") or {}, repair.token_usage)
        return {
            "answer": repair.content,
            "citations": [_citation(i, state["selected"][i - 1]) for i in citation_ids],
            "prompt_attempts": state.get("prompt_attempts", [])
            + [{"purpose": "citation_repair", "system": SYSTEM_PROMPT, "user": repair_prompt}],
            "token_usage": merged,
            "generation_latency_ms": (state.get("generation_latency_ms") or 0)
            + (repair.total_latency_ms or 0),
        }

    def fail(state: RagState) -> dict:
        raise AppError(
            code="INVALID_LLM_CITATIONS",
            message="LLM response did not contain valid evidence citations",
            status_code=502,
            retryable=True,
        )

    def route_abstained(state: RagState) -> str:
        return "END" if state.get("abstained") else "generate"

    def route_after_generate(state: RagState) -> str:
        return "end" if state["citations"] else "repair_citations"

    def route_after_repair(state: RagState) -> str:
        return "end" if state["citations"] else "fail"

    graph.add_node("rewrite_query", rewrite_query)
    graph.add_node("retrieve", retrieve)
    graph.add_node("select_context", select_context)
    graph.add_node("generate", generate)
    graph.add_node("repair_citations", repair_citations)
    graph.add_node("fail", fail)

    graph.add_edge(START, "rewrite_query")
    graph.add_edge("rewrite_query", "retrieve")
    graph.add_edge("retrieve", "select_context")
    graph.add_conditional_edges(
        "select_context",
        route_abstained,
        {"END": END, "generate": "generate"},
    )
    graph.add_conditional_edges(
        "generate",
        route_after_generate,
        {"end": END, "repair_citations": "repair_citations"},
    )
    graph.add_conditional_edges(
        "repair_citations",
        route_after_repair,
        {"end": END, "fail": "fail"},
    )
    graph.add_edge("fail", END)

    return graph.compile()


def build_rag_result(state: RagState, query: str) -> RagResult:
    """把图终态还原为现有 RagResult 接口，便于 trace/API 复用。"""
    rewritten = state.get("rewritten_query")
    return RagResult(
        answer=state["answer"],
        citations=state.get("citations", []),
        abstained=state.get("abstained", False),
        retrieval_latency_ms=state.get("retrieval_latency_ms", 0.0),
        rewritten_query=rewritten if rewritten != query else None,
        prompt={"attempts": state.get("prompt_attempts", [])},
        token_usage=state.get("token_usage", {}),
        generation_latency_ms=state.get("generation_latency_ms") or None,
        first_token_latency_ms=state.get("first_token_latency_ms"),
        retrieval_hits=[_trace_hit(hit) for hit in state.get("selected", [])],
    )

