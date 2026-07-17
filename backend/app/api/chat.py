import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import suppress
from time import perf_counter
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from backend.app.core.errors import AppError
from backend.app.core.security import get_current_principal
from backend.app.memory.factory import get_conversation_service
from backend.app.memory.service import ConversationService
from backend.app.rag.factory import get_rag_service
from backend.app.rag.service import RagService
from backend.app.schemas.chat import ChatRequest, ChatResponse
from backend.app.tracing.factory import get_trace_service
from backend.app.tracing.service import TraceService
from backend.app.vectorstore.models import Principal, RetrievalFilters

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])
_session_generation_locks: dict[UUID, asyncio.Lock] = {}


@router.post("", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[RagService, Depends(get_rag_service)],
    conversations: Annotated[ConversationService, Depends(get_conversation_service)],
    traces: Annotated[TraceService, Depends(get_trace_service)],
) -> ChatResponse:
    lock = await _acquire_session_generation(body.session_id)
    try:
        result = await _answer(
            body, principal, service, conversations, traces, UUID(request.state.request_id)
        )
    finally:
        _release_session_generation(body.session_id, lock)
    return ChatResponse(
        request_id=request.state.request_id,
        **result.model_dump(),
    )


@router.post("/stream")
async def chat_stream(
    body: ChatRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[RagService, Depends(get_rag_service)],
    conversations: Annotated[ConversationService, Depends(get_conversation_service)],
    traces: Annotated[TraceService, Depends(get_trace_service)],
) -> StreamingResponse:
    request_id = request.state.request_id

    async def events() -> AsyncIterator[str]:
        yield _sse("session", {"request_id": request_id})
        yield _sse("retrieval", {"status": "started"})
        lock: asyncio.Lock | None = None
        try:
            lock = await _acquire_session_generation(body.session_id)
            answer_task = asyncio.create_task(
                _answer(body, principal, service, conversations, traces, UUID(request_id))
            )
            while not answer_task.done():
                await asyncio.sleep(0.25)
                if await request.is_disconnected():
                    answer_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await answer_task
                    return
                yield ": keepalive\n\n"
            result = await answer_task
            yield _sse(
                "retrieval",
                {
                    "status": "completed",
                    "latency_ms": result.retrieval_latency_ms,
                    "citation_count": len(result.citations),
                },
            )
            for citation in result.citations:
                yield _sse("citation", citation.model_dump(mode="json"))
            for token in _text_chunks(result.answer):
                yield _sse("token", {"content": token})
                await asyncio.sleep(0)
            yield _sse(
                "done",
                {
                    "request_id": request_id,
                    "abstained": result.abstained,
                },
            )
        except AppError as error:
            yield _sse(
                "error",
                {
                    "request_id": request_id,
                    "code": error.code,
                    "message": error.message,
                    "retryable": error.retryable,
                },
            )
        finally:
            _release_session_generation(body.session_id, lock)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _answer(
    body: ChatRequest,
    principal: Principal,
    service: RagService,
    conversations: ConversationService,
    traces: TraceService,
    request_id: UUID,
):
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
    return result


def _sse(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n"


def _text_chunks(text: str, size: int = 24) -> list[str]:
    return [text[index : index + size] for index in range(0, len(text), size)]


async def _acquire_session_generation(session_id: UUID | None) -> asyncio.Lock | None:
    if session_id is None:
        return None
    lock = _session_generation_locks.setdefault(session_id, asyncio.Lock())
    if lock.locked():
        raise AppError(
            code="SESSION_GENERATION_IN_PROGRESS",
            message="this session already has an active generation request",
            status_code=409,
            retryable=True,
        )
    await lock.acquire()
    return lock


def _release_session_generation(session_id: UUID | None, lock: asyncio.Lock | None) -> None:
    if session_id is None or lock is None:
        return
    if lock.locked():
        lock.release()
    if not lock.locked():
        _session_generation_locks.pop(session_id, None)
