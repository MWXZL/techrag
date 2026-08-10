"""LangGraph 版确定性排障 Agent。

把现有 4 工具固定流程（search -> section -> [compare] -> plan）表达为
StateGraph 的节点 DAG，条件边处理版本对比与"无证据拒答"。工具执行复用现有
ToolRegistry（含超时/审计/参数校验）。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph

from backend.app.agent.models import AgentFilters, ToolContext, ToolExecution
from backend.app.agent.registry import ToolRegistry
from backend.app.vectorstore.models import Principal

__all__ = ["AgentState", "AgentDeps", "build_agent_graph", "MAX_TOOL_CALLS"]


MAX_TOOL_CALLS = 5


class AgentState(TypedDict):
    request_id: UUID
    kb_id: UUID
    issue: str
    principal: Principal
    filters: AgentFilters
    from_version: str | None
    to_version: str | None

    tool_executions: list[ToolExecution]
    evidence: list[dict[str, Any]]
    plan: dict[str, Any] | None
    abstained: bool
    generation_meta: dict[str, Any]


@dataclass(frozen=True)
class AgentDeps:
    registry: ToolRegistry


def build_agent_graph(deps: AgentDeps, *, max_tool_calls: int = MAX_TOOL_CALLS):
    graph = StateGraph(AgentState)

    def _context(state: AgentState) -> ToolContext:
        return ToolContext(
            request_id=state["request_id"],
            knowledge_base_id=state["kb_id"],
            principal=state["principal"],
        )

    async def _run_tool(
        state: AgentState, name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]:
        if len(state["tool_executions"]) >= max_tool_calls:
            from backend.app.core.errors import AppError

            raise AppError(
                code="TOOL_CALL_LIMIT_EXCEEDED",
                message="agent exceeded the tool call limit",
                status_code=422,
            )
        execution = await deps.registry.execute(
            name=name,
            arguments=arguments,
            context=_context(state),
            sequence=len(state["tool_executions"]) + 1,
        )
        return {
            "tool_executions": state["tool_executions"] + [execution],
            "evidence": state["evidence"] + [execution.result],
        }

    async def search_knowledge(state: AgentState) -> dict[str, Any]:
        update = await _run_tool(
            state,
            "search_knowledge",
            {
                "query": state["issue"],
                "filters": state["filters"].model_dump(),
                "top_k": 8,
            },
        )
        hits = list(update["evidence"][-1].get("hits", []))
        return {**update, "abstained": not hits}

    async def get_document_section(state: AgentState) -> dict[str, Any]:
        hits = state["evidence"][-1].get("hits", [])
        top_hit = hits[0]
        return await _run_tool(
            state,
            "get_document_section",
            {
                "document_id": top_hit["document_id"],
                "ordinal": top_hit.get("ordinal", 0),
                "window": 1,
            },
        )

    async def compare_versions(state: AgentState) -> dict[str, Any]:
        return await _run_tool(
            state,
            "compare_versions",
            {
                "topic": state["issue"],
                "from_version": state["from_version"],
                "to_version": state["to_version"],
                "project": state["filters"].project,
                "module": state["filters"].module,
            },
        )

    async def build_plan(state: AgentState) -> dict[str, Any]:
        update = await _run_tool(
            state,
            "build_troubleshooting_plan",
            {"issue": state["issue"], "evidence": state["evidence"]},
        )
        plan_data = update["evidence"][-1]
        generation = plan_data.pop("_generation", {})
        return {
            **update,
            "plan": plan_data,
            "generation_meta": generation,
        }

    def route_after_search(state: AgentState) -> str:
        return "abstain" if state.get("abstained") else "get_document_section"

    def route_after_section(state: AgentState) -> str:
        if state["from_version"] and state["to_version"]:
            return "compare_versions"
        return "build_plan"

    graph.add_node("search_knowledge", search_knowledge)
    graph.add_node("get_document_section", get_document_section)
    graph.add_node("compare_versions", compare_versions)
    graph.add_node("build_plan", build_plan)

    graph.add_edge(START, "search_knowledge")
    graph.add_conditional_edges(
        "search_knowledge",
        route_after_search,
        {"abstain": END, "get_document_section": "get_document_section"},
    )
    graph.add_conditional_edges(
        "get_document_section",
        route_after_section,
        {"compare_versions": "compare_versions", "build_plan": "build_plan"},
    )
    graph.add_edge("compare_versions", "build_plan")
    graph.add_edge("build_plan", END)

    return graph.compile()
