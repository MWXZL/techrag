import asyncio
from time import perf_counter
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from backend.app.agent.audit import ToolCallObserver
from backend.app.agent.models import ToolContext, ToolExecution
from backend.app.core.errors import AppError


class AgentTool(Protocol):
    name: str
    args_model: type[BaseModel]

    async def execute(self, arguments: BaseModel, context: ToolContext) -> dict[str, Any]: ...


class ToolRegistry:
    def __init__(
        self,
        *,
        timeout_seconds: float = 15.0,
        observer: ToolCallObserver | None = None,
    ) -> None:
        self._tools: dict[str, AgentTool] = {}
        self._timeout_seconds = timeout_seconds
        self._observer = observer

    def register(self, tool: AgentTool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"tool already registered: {tool.name}")
        self._tools[tool.name] = tool

    @property
    def names(self) -> list[str]:
        return sorted(self._tools)

    async def execute(
        self,
        *,
        name: str,
        arguments: dict[str, Any],
        context: ToolContext,
        sequence: int,
    ) -> ToolExecution:
        tool = self._tools.get(name)
        if tool is None:
            raise AppError(code="UNKNOWN_TOOL", message=f"unknown tool: {name}", status_code=422)
        started = perf_counter()
        try:
            validated = tool.args_model.model_validate(arguments)
        except ValidationError as error:
            await self._record(
                context=context,
                sequence=sequence,
                name=name,
                arguments=arguments,
                result={},
                status="failed",
                error_code="INVALID_TOOL_ARGUMENTS",
                started=started,
            )
            raise AppError(
                code="INVALID_TOOL_ARGUMENTS",
                message=f"invalid arguments for {name}",
                status_code=422,
                details={"validation_errors": error.errors(include_url=False)},
            ) from error

        try:
            result = await asyncio.wait_for(
                tool.execute(validated, context), timeout=self._timeout_seconds
            )
        except TimeoutError as error:
            await self._record(
                context=context,
                sequence=sequence,
                name=name,
                arguments=validated.model_dump(mode="json"),
                result={},
                status="failed",
                error_code="TOOL_TIMEOUT",
                started=started,
            )
            raise AppError(
                code="TOOL_TIMEOUT",
                message=f"tool timed out: {name}",
                status_code=504,
                retryable=True,
            ) from error
        except AppError as error:
            await self._record(
                context=context,
                sequence=sequence,
                name=name,
                arguments=validated.model_dump(mode="json"),
                result=getattr(error, "tool_result", {}),
                status="failed",
                error_code=error.code,
                started=started,
            )
            raise
        except Exception as error:
            await self._record(
                context=context,
                sequence=sequence,
                name=name,
                arguments=validated.model_dump(mode="json"),
                result={},
                status="failed",
                error_code="TOOL_EXECUTION_FAILED",
                started=started,
            )
            raise AppError(
                code="TOOL_EXECUTION_FAILED",
                message=f"tool execution failed: {name}",
                status_code=502,
                retryable=True,
            ) from error
        execution = ToolExecution(
            sequence=sequence,
            tool_name=name,
            arguments=validated.model_dump(mode="json"),
            result=result,
            latency_ms=round((perf_counter() - started) * 1000, 2),
        )
        await self._record(
            context=context,
            sequence=sequence,
            name=name,
            arguments=execution.arguments,
            result=execution.result,
            status="succeeded",
            error_code=None,
            started=started,
        )
        return execution

    async def _record(
        self,
        *,
        context: ToolContext,
        sequence: int,
        name: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
        status: str,
        error_code: str | None,
        started: float,
    ) -> None:
        if self._observer is None:
            return
        await self._observer.record(
            context=context,
            sequence=sequence,
            tool_name=name,
            arguments=arguments,
            result=result,
            status=status,
            error_code=error_code,
            latency_ms=round((perf_counter() - started) * 1000, 2),
        )
