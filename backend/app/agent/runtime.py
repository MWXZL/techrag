from typing import Any
from uuid import UUID

from backend.app.agent.models import (
    AgentFilters,
    AgentResult,
    ToolContext,
    ToolExecution,
    TroubleshootingPlan,
)
from backend.app.agent.registry import ToolRegistry
from backend.app.core.errors import AppError
from backend.app.vectorstore.models import Principal


class TroubleshootingAgent:
    def __init__(self, registry: ToolRegistry, *, max_tool_calls: int = 5) -> None:
        self._registry = registry
        self._max_tool_calls = max_tool_calls

    async def run(
        self,
        *,
        request_id: UUID,
        knowledge_base_id: UUID,
        issue: str,
        principal: Principal,
        filters: AgentFilters,
        from_version: str | None = None,
        to_version: str | None = None,
    ) -> AgentResult:
        context = ToolContext(
            request_id=request_id,
            knowledge_base_id=knowledge_base_id,
            principal=principal,
        )
        executions: list[ToolExecution] = []

        async def call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            if len(executions) >= self._max_tool_calls:
                raise AppError(
                    code="TOOL_CALL_LIMIT_EXCEEDED",
                    message="agent exceeded the tool call limit",
                    status_code=422,
                )
            execution = await self._registry.execute(
                name=name,
                arguments=arguments,
                context=context,
                sequence=len(executions) + 1,
            )
            executions.append(execution)
            return execution.result

        search_result = await call(
            "search_knowledge",
            {
                "query": issue,
                "filters": filters.model_dump(),
                "top_k": 8,
            },
        )
        hits = list(search_result.get("hits", []))
        if not hits:
            return AgentResult(
                plan=TroubleshootingPlan(
                    summary="知识库中没有足够证据生成排障计划。",
                    hypotheses=[],
                    missing_information=["错误日志", "运行版本", "相关模块配置"],
                ),
                tool_executions=executions,
                abstained=True,
            )

        top_hit = hits[0]
        section_result = await call(
            "get_document_section",
            {
                "document_id": top_hit["document_id"],
                "ordinal": top_hit.get("ordinal", 0),
                "window": 1,
            },
        )
        evidence: list[dict[str, Any]] = [*hits, section_result]

        if from_version and to_version:
            comparison = await call(
                "compare_versions",
                {
                    "topic": issue,
                    "from_version": from_version,
                    "to_version": to_version,
                    "project": filters.project,
                    "module": filters.module,
                },
            )
            evidence.append(comparison)

        plan_data = await call(
            "build_troubleshooting_plan",
            {"issue": issue, "evidence": evidence},
        )
        generation = plan_data.pop("_generation", {})
        return AgentResult(
            plan=TroubleshootingPlan.model_validate(plan_data),
            tool_executions=executions,
            prompt=generation.get("prompt", {}),
            token_usage=generation.get("token_usage", {}),
            generation_latency_ms=generation.get("generation_latency_ms"),
            first_token_latency_ms=generation.get("first_token_latency_ms"),
        )
