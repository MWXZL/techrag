from time import perf_counter
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query

from backend.app.agent.factory import get_troubleshooting_agent
from backend.app.agent.models import AgentFilters
from backend.app.agent.runtime import TroubleshootingAgent
from backend.app.core.errors import AppError
from backend.app.core.security import get_current_principal
from backend.app.rag.factory import get_rag_service
from backend.app.rag.service import RagService
from backend.app.schemas.trace import ToolCallResponse, TraceResponse
from backend.app.tracing.factory import get_trace_service
from backend.app.tracing.service import TraceService
from backend.app.vectorstore.models import Principal, RetrievalFilters

router = APIRouter(prefix="/api/v1/traces", tags=["traces"])


@router.get("", response_model=list[TraceResponse])
async def list_traces(
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[TraceService, Depends(get_trace_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[TraceResponse]:
    return [
        TraceResponse.model_validate(item) for item in await service.list_recent(principal, limit)
    ]


@router.get("/{request_id}", response_model=TraceResponse)
async def get_trace(
    request_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[TraceService, Depends(get_trace_service)],
) -> TraceResponse:
    trace = await service.get(request_id, principal)
    tool_calls = await service.list_tool_calls(request_id, principal)
    response = TraceResponse.model_validate(trace)
    response.tool_calls = [ToolCallResponse.model_validate(item) for item in tool_calls]
    return response


@router.post("/{request_id}/replay", response_model=TraceResponse)
async def replay_trace(
    request_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[TraceService, Depends(get_trace_service)],
    rag: Annotated[RagService, Depends(get_rag_service)],
    agent: Annotated[TroubleshootingAgent, Depends(get_troubleshooting_agent)],
) -> TraceResponse:
    original = await service.get(request_id, principal)
    replay_id = uuid4()
    started = perf_counter()
    try:
        if original.operation == "agent":
            result = await agent.run(
                request_id=replay_id,
                knowledge_base_id=original.knowledge_base_id,
                issue=original.query,
                principal=principal,
                filters=AgentFilters(**original.filters),
            )
            await service.record_agent_success(
                request_id=replay_id,
                principal=principal,
                knowledge_base_id=original.knowledge_base_id,
                query=original.query,
                filters=original.filters,
                result=result,
                total_latency_ms=_elapsed_ms(started),
                replay_of=request_id,
            )
        else:
            result = await rag.answer(
                knowledge_base_id=original.knowledge_base_id,
                query=original.query,
                principal=principal,
                filters=RetrievalFilters(**original.filters),
            )
            await service.record_success(
                request_id=replay_id,
                principal=principal,
                knowledge_base_id=original.knowledge_base_id,
                session_id=None,
                query=original.query,
                filters=original.filters,
                result=result,
                total_latency_ms=_elapsed_ms(started),
                replay_of=request_id,
            )
    except AppError as error:
        await service.record_error(
            request_id=replay_id,
            principal=principal,
            knowledge_base_id=original.knowledge_base_id,
            session_id=None,
            query=original.query,
            filters=original.filters,
            error=error,
            total_latency_ms=_elapsed_ms(started),
            retrieval_results=getattr(error, "trace_retrieval_hits", []),
            retrieval_latency_ms=getattr(error, "trace_retrieval_latency_ms", None),
            rewritten_query=getattr(error, "trace_rewritten_query", None),
            prompt=getattr(error, "trace_prompt", None),
            token_usage=getattr(error, "trace_token_usage", None),
            generation_latency_ms=getattr(error, "trace_generation_latency_ms", None),
            first_token_latency_ms=getattr(error, "trace_first_token_latency_ms", None),
            operation=original.operation,
            replay_of=request_id,
        )
    return await get_trace(replay_id, principal, service)


def _elapsed_ms(started: float) -> float:
    return round((perf_counter() - started) * 1000, 2)
