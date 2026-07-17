from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.agent.models import ToolContext
from backend.app.db.models import ToolCall


class ToolCallObserver(Protocol):
    async def record(
        self,
        *,
        context: ToolContext,
        sequence: int,
        tool_name: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
        status: str,
        error_code: str | None,
        latency_ms: float,
    ) -> None: ...


class ToolCallAuditService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def record(
        self,
        *,
        context: ToolContext,
        sequence: int,
        tool_name: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
        status: str,
        error_code: str | None,
        latency_ms: float,
    ) -> None:
        async with self._session_factory() as db, db.begin():
            db.add(
                ToolCall(
                    request_id=context.request_id,
                    user_id=context.principal.user_id,
                    knowledge_base_id=context.knowledge_base_id,
                    sequence=sequence,
                    tool_name=tool_name,
                    arguments=arguments,
                    result=result,
                    status=status,
                    error_code=error_code,
                    latency_ms=latency_ms,
                )
            )
