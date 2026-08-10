"""LangGraph 并排版本 API：/api/v2 前缀，与主线 v1 共存。"""
from __future__ import annotations

from time import perf_counter
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from backend.app.core.errors import AppError
from backend.app.core.security import get_current_principal
from backend.app.memory.factory import get_conversation_service
from backend.app.memory.service import ConversationService
from backend.app.schemas.agent import TroubleshootingRequest, TroubleshootingResponse
from backend.app.schemas.chat import ChatRequest, ChatResponse
from backend.app.tracing.factory import get_trace_service
from backend.app.tracing.service import TraceService
from backend.app.vectorstore.models import Principal, RetrievalFilters
from backend.langchain_app.agent.service import LangGraphAgent
from backend.langchain_app.factory import (
    get_langgraph_agent,
    get_langgraph_rag_service,
)
from backend.langchain_app.rag.service import LangGraphRagService

router = APIRouter(prefix="/api/v2", tags=["langgraph"])


@router.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[LangGraphRagService, Depends(get_langgraph_rag_service)],
    conversations: Annotated[ConversationService, Depends(get_conversation_service)],
    traces: Annotated[TraceService, Depends(get_trace_service)],
) -> ChatResponse:
    request_id = UUID(request.state.request_id)
    started = perf_counter()
    history = []
    if body.session_id is not None:
        history = await conversations.recent_context(
            session_id=body.session_id,
            knowledge_base_id=body.knowledge_base_id,
            principal=principal,
        )
    filters = RetrievalFilters(**body.filters.model_dump())
    try:
        result = await service.answer(
            knowledge_base_id=body.knowledge_base_id,
            query=body.query,
            principal=principal,
            filters=filters,
            candidate_limit=body.candidate_limit,
            top_k=body.top_k,
            score_threshold=body.score_threshold,
            history=history,
        )
    except AppError as error:
        await traces.record_error(
            request_id=request_id,
            principal=principal,
            knowledge_base_id=body.knowledge_base_id,
            session_id=body.session_id,
            query=body.query,
            filters=filters.model_dump(),
            error=error,
            total_latency_ms=round((perf_counter() - started) * 1000, 2),
            retrieval_results=getattr(error, "trace_retrieval_hits", []),
            retrieval_latency_ms=getattr(error, "trace_retrieval_latency_ms", None),
            rewritten_query=getattr(error, "trace_rewritten_query", None),
            prompt=getattr(error, "trace_prompt", None),
            token_usage=getattr(error, "trace_token_usage", None),
            generation_latency_ms=getattr(error, "trace_generation_latency_ms", None),
            first_token_latency_ms=getattr(error, "trace_first_token_latency_ms", None),
        )
        raise
    if body.session_id is not None:
        await conversations.append_exchange(
            session_id=body.session_id,
            principal=principal,
            request_id=request_id,
            query=body.query,
            answer=result.answer,
            citations=[item.model_dump(mode="json") for item in result.citations],
        )
    await traces.record_success(
        request_id=request_id,
        principal=principal,
        knowledge_base_id=body.knowledge_base_id,
        session_id=body.session_id,
        query=body.query,
        filters=filters.model_dump(),
        result=result,
        total_latency_ms=round((perf_counter() - started) * 1000, 2),
    )
    return ChatResponse(request_id=str(request_id), **result.model_dump())


@router.post("/agent/troubleshoot", response_model=TroubleshootingResponse)
async def troubleshoot(
    body: TroubleshootingRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_current_principal)],
    agent: Annotated[LangGraphAgent, Depends(get_langgraph_agent)],
    traces: Annotated[TraceService, Depends(get_trace_service)],
) -> TroubleshootingResponse:
    request_id = UUID(request.state.request_id)
    started = perf_counter()
    try:
        result = await agent.run(
            request_id=request_id,
            knowledge_base_id=body.knowledge_base_id,
            issue=body.issue,
            principal=principal,
            filters=body.filters,
            from_version=body.from_version,
            to_version=body.to_version,
        )
    except AppError as error:
        await traces.record_error(
            request_id=request_id,
            principal=principal,
            knowledge_base_id=body.knowledge_base_id,
            session_id=None,
            query=body.issue,
            filters=body.filters.model_dump(),
            error=error,
            total_latency_ms=round((perf_counter() - started) * 1000, 2),
            operation="agent",
            prompt=getattr(error, "trace_prompt", None),
            token_usage=getattr(error, "trace_token_usage", None),
            generation_latency_ms=getattr(error, "trace_generation_latency_ms", None),
            first_token_latency_ms=getattr(error, "trace_first_token_latency_ms", None),
        )
        raise
    await traces.record_agent_success(
        request_id=request_id,
        principal=principal,
        knowledge_base_id=body.knowledge_base_id,
        query=body.issue,
        filters=body.filters.model_dump(),
        result=result,
        total_latency_ms=round((perf_counter() - started) * 1000, 2),
    )
    return TroubleshootingResponse(request_id=request_id, **result.model_dump())
