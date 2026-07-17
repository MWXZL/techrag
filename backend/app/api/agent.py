from time import perf_counter
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from backend.app.agent.factory import get_troubleshooting_agent
from backend.app.agent.runtime import TroubleshootingAgent
from backend.app.core.errors import AppError
from backend.app.core.security import get_current_principal
from backend.app.schemas.agent import TroubleshootingRequest, TroubleshootingResponse
from backend.app.tracing.factory import get_trace_service
from backend.app.tracing.service import TraceService
from backend.app.vectorstore.models import Principal

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])


@router.post("/troubleshoot", response_model=TroubleshootingResponse)
async def troubleshoot(
    body: TroubleshootingRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_current_principal)],
    agent: Annotated[TroubleshootingAgent, Depends(get_troubleshooting_agent)],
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
