import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.agent.models import AgentResult
from backend.app.core.errors import AppError
from backend.app.db.models import RequestTrace, ToolCall
from backend.app.rag.models import RagResult
from backend.app.vectorstore.models import Principal


class TraceService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def record_success(
        self,
        *,
        request_id: UUID,
        principal: Principal,
        knowledge_base_id: UUID,
        session_id: UUID | None,
        query: str,
        filters: dict[str, object],
        result: RagResult,
        total_latency_ms: float,
        replay_of: UUID | None = None,
    ) -> None:
        await self._save(
            RequestTrace(
                request_id=request_id,
                user_id=principal.user_id,
                knowledge_base_id=knowledge_base_id,
                session_id=session_id,
                query=query,
                rewritten_query=result.rewritten_query,
                operation="chat",
                replay_of=replay_of,
                filters=filters,
                retrieval_results=result.retrieval_hits,
                answer=result.answer,
                status="succeeded",
                retrieval_latency_ms=result.retrieval_latency_ms,
                generation_latency_ms=result.generation_latency_ms,
                first_token_latency_ms=result.first_token_latency_ms,
                total_latency_ms=total_latency_ms,
                prompt=result.prompt,
                token_usage=result.token_usage,
            )
        )

    async def record_error(
        self,
        *,
        request_id: UUID,
        principal: Principal,
        knowledge_base_id: UUID,
        session_id: UUID | None,
        query: str,
        filters: dict[str, object],
        error: AppError,
        total_latency_ms: float,
        retrieval_results: list[dict[str, object]] | None = None,
        retrieval_latency_ms: float | None = None,
        operation: str = "chat",
        replay_of: UUID | None = None,
        rewritten_query: str | None = None,
        prompt: dict[str, object] | None = None,
        token_usage: dict[str, int] | None = None,
        generation_latency_ms: float | None = None,
        first_token_latency_ms: float | None = None,
    ) -> None:
        await self._save(
            RequestTrace(
                request_id=request_id,
                user_id=principal.user_id,
                knowledge_base_id=knowledge_base_id,
                session_id=session_id,
                query=query,
                rewritten_query=rewritten_query,
                operation=operation,
                replay_of=replay_of,
                filters=filters,
                retrieval_results=retrieval_results or [],
                answer=None,
                status="failed",
                error_code=error.code,
                retrieval_latency_ms=retrieval_latency_ms,
                generation_latency_ms=generation_latency_ms,
                first_token_latency_ms=first_token_latency_ms,
                total_latency_ms=total_latency_ms,
                prompt=prompt or {},
                token_usage=token_usage or {},
            )
        )

    async def record_agent_success(
        self,
        *,
        request_id: UUID,
        principal: Principal,
        knowledge_base_id: UUID,
        query: str,
        filters: dict[str, object],
        result: AgentResult,
        total_latency_ms: float,
        replay_of: UUID | None = None,
    ) -> None:
        search_results: list[dict[str, object]] = []
        if result.tool_executions:
            hits = result.tool_executions[0].result.get("hits", [])
            if isinstance(hits, list):
                search_results = hits
        await self._save(
            RequestTrace(
                request_id=request_id,
                user_id=principal.user_id,
                knowledge_base_id=knowledge_base_id,
                session_id=None,
                query=query,
                rewritten_query=None,
                operation="agent",
                replay_of=replay_of,
                filters=filters,
                retrieval_results=search_results,
                answer=json.dumps(result.plan.model_dump(mode="json"), ensure_ascii=False),
                status="succeeded",
                generation_latency_ms=result.generation_latency_ms,
                first_token_latency_ms=result.first_token_latency_ms,
                total_latency_ms=total_latency_ms,
                prompt=result.prompt,
                token_usage=result.token_usage,
            )
        )

    async def get(self, request_id: UUID, principal: Principal) -> RequestTrace:
        async with self._session_factory() as db:
            trace = await db.get(RequestTrace, request_id)
            if trace is None:
                raise AppError(
                    code="TRACE_NOT_FOUND", message="trace does not exist", status_code=404
                )
            if trace.user_id != principal.user_id:
                raise AppError(code="FORBIDDEN", message="trace access denied", status_code=403)
            return trace

    async def list_recent(self, principal: Principal, limit: int = 50) -> list[RequestTrace]:
        async with self._session_factory() as db:
            return list(
                await db.scalars(
                    select(RequestTrace)
                    .where(RequestTrace.user_id == principal.user_id)
                    .order_by(RequestTrace.created_at.desc())
                    .limit(limit)
                )
            )

    async def _save(self, trace: RequestTrace) -> None:
        async with self._session_factory() as db, db.begin():
            await db.merge(trace)

    async def list_tool_calls(self, request_id: UUID, principal: Principal) -> list[ToolCall]:
        await self.get(request_id, principal)
        async with self._session_factory() as db:
            return list(
                await db.scalars(
                    select(ToolCall)
                    .where(ToolCall.request_id == request_id)
                    .order_by(ToolCall.sequence.asc())
                )
            )
