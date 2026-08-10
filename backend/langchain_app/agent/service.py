"""LangGraph 版排障 Agent：保持与主线 TroubleshootingAgent.run 相同的接口。"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from backend.app.agent.models import AgentFilters, AgentResult, TroubleshootingPlan
from backend.app.vectorstore.models import Principal
from backend.langchain_app.agent.graph import AgentDeps, AgentState, build_agent_graph

ABSTAINED_PLAN = TroubleshootingPlan(
    summary="知识库中没有足够证据生成排障计划。",
    hypotheses=[],
    missing_information=["错误日志", "运行版本", "相关模块配置"],
)

__all__ = ["LangGraphAgent"]


@dataclass
class LangGraphAgent:
    deps: AgentDeps
    max_tool_calls: int = 5

    def __post_init__(self) -> None:
        self._compiled = build_agent_graph(self.deps, max_tool_calls=self.max_tool_calls)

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
        initial: AgentState = {
            "request_id": request_id,
            "kb_id": knowledge_base_id,
            "issue": issue,
            "principal": principal,
            "filters": filters,
            "from_version": from_version,
            "to_version": to_version,
            "tool_executions": [],
            "evidence": [],
            "plan": None,
            "abstained": False,
            "generation_meta": {},
        }
        final = await self._compiled.ainvoke(initial)
        return AgentResult(
            plan=(
                ABSTAINED_PLAN
                if final.get("abstained") or final.get("plan") is None
                else TroubleshootingPlan.model_validate(final["plan"])
            ),
            tool_executions=final.get("tool_executions", []),
            abstained=final.get("abstained", False),
            prompt=final.get("generation_meta", {}).get("prompt", {}),
            token_usage=final.get("generation_meta", {}).get("token_usage", {}),
            generation_latency_ms=final.get("generation_meta", {}).get(
                "generation_latency_ms"
            ),
            first_token_latency_ms=final.get("generation_meta", {}).get(
                "first_token_latency_ms"
            ),
        )
