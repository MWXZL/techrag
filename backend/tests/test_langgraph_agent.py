from uuid import uuid4

import pytest

from backend.app.agent.models import AgentFilters, ToolExecution
from backend.app.vectorstore.models import Principal
from backend.langchain_app.agent.graph import AgentDeps
from backend.langchain_app.agent.service import LangGraphAgent


class FakeRegistry:
    def __init__(self, results: dict[str, dict]) -> None:
        self.results = results
        self.calls: list[str] = []

    async def execute(
        self, *, name: str, arguments: dict, context: object, sequence: int
    ) -> ToolExecution:
        self.calls.append(name)
        return ToolExecution(
            sequence=sequence,
            tool_name=name,
            arguments=arguments,
            result=self.results[name],
            latency_ms=1.0,
        )


def _search_result(hits: list[dict]) -> dict:
    return {"hits": hits, "latency_ms": 1.0}


def _section_result() -> dict:
    return {"document_id": str(uuid4()), "title": "Guide", "sections": []}


def _plan_result() -> dict:
    return {
        "summary": "检查超时配置",
        "hypotheses": [],
        "missing_information": [],
        "_generation": {"token_usage": {"total_tokens": 10}},
    }


def _registry_with_hits() -> FakeRegistry:
    return FakeRegistry(
        {
            "search_knowledge": _search_result(
                [{"document_id": str(uuid4()), "ordinal": 0}]
            ),
            "get_document_section": _section_result(),
            "build_troubleshooting_plan": _plan_result(),
        }
    )


async def _run(agent: LangGraphAgent, *, from_version=None, to_version=None):
    return await agent.run(
        request_id=uuid4(),
        knowledge_base_id=uuid4(),
        issue="工具调用超时",
        principal=Principal(user_id=uuid4()),
        filters=AgentFilters(),
        from_version=from_version,
        to_version=to_version,
    )


@pytest.mark.asyncio
async def test_langgraph_agent_builds_plan_through_tools() -> None:
    registry = _registry_with_hits()
    agent = LangGraphAgent(AgentDeps(registry=registry))

    result = await _run(agent)

    assert registry.calls == [
        "search_knowledge",
        "get_document_section",
        "build_troubleshooting_plan",
    ]
    assert result.abstained is False
    assert result.plan.summary == "检查超时配置"
    assert result.token_usage == {"total_tokens": 10}


@pytest.mark.asyncio
async def test_langgraph_agent_abstains_when_search_has_no_hits() -> None:
    registry = FakeRegistry(
        {
            "search_knowledge": _search_result([]),
        }
    )
    agent = LangGraphAgent(AgentDeps(registry=registry))

    result = await _run(agent)

    assert registry.calls == ["search_knowledge"]
    assert result.abstained is True
    assert result.plan.summary == "知识库中没有足够证据生成排障计划。"


@pytest.mark.asyncio
async def test_langgraph_agent_compares_versions_when_requested() -> None:
    registry = _registry_with_hits()
    registry.results["compare_versions"] = {"topic": "超时", "versions": {}}
    agent = LangGraphAgent(AgentDeps(registry=registry))

    result = await _run(agent, from_version="v2.4", to_version="v2.5")

    assert registry.calls == [
        "search_knowledge",
        "get_document_section",
        "compare_versions",
        "build_troubleshooting_plan",
    ]
    assert result.abstained is False
