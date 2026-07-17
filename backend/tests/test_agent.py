import json
from typing import Any
from uuid import uuid4

import pytest
from pydantic import BaseModel, Field

from backend.app.agent.models import AgentFilters, ToolContext
from backend.app.agent.registry import ToolRegistry
from backend.app.agent.runtime import TroubleshootingAgent
from backend.app.agent.tools import BuildTroubleshootingPlanTool
from backend.app.core.errors import AppError
from backend.app.llm.base import LLMGeneration
from backend.app.vectorstore.models import Principal


class Args(BaseModel):
    value: str = Field(min_length=1)


class EchoTool:
    name = "echo"
    args_model = Args

    async def execute(self, arguments: BaseModel, context: ToolContext) -> dict[str, Any]:
        del context
        args = Args.model_validate(arguments)
        return {"value": args.value}


@pytest.mark.asyncio
async def test_registry_validates_arguments_and_returns_observable_execution() -> None:
    registry = ToolRegistry()
    registry.register(EchoTool())
    context = ToolContext(
        request_id=uuid4(),
        knowledge_base_id=uuid4(),
        principal=Principal(user_id=uuid4()),
    )

    execution = await registry.execute(
        name="echo", arguments={"value": "ok"}, context=context, sequence=1
    )

    assert execution.tool_name == "echo"
    assert execution.result == {"value": "ok"}
    assert execution.latency_ms >= 0

    with pytest.raises(AppError) as captured:
        await registry.execute(name="echo", arguments={"value": ""}, context=context, sequence=2)
    assert captured.value.code == "INVALID_TOOL_ARGUMENTS"


class WorkflowTool:
    class EmptyArgs(BaseModel):
        model_config = {"extra": "allow"}

    args_model = EmptyArgs

    def __init__(self, name: str, result: dict[str, Any]) -> None:
        self.name = name
        self._result = result

    async def execute(self, arguments: BaseModel, context: ToolContext) -> dict[str, Any]:
        del arguments, context
        return self._result


@pytest.mark.asyncio
async def test_agent_runs_bounded_troubleshooting_state_machine() -> None:
    registry = ToolRegistry()
    registry.register(
        WorkflowTool(
            "search_knowledge",
            {"hits": [{"document_id": str(uuid4()), "ordinal": 2, "content": "timeout"}]},
        )
    )
    registry.register(WorkflowTool("get_document_section", {"sections": [{"content": "30s"}]}))
    registry.register(WorkflowTool("compare_versions", {"versions": {"1.0": [], "2.0": []}}))
    registry.register(
        WorkflowTool(
            "build_troubleshooting_plan",
            {
                "summary": "Check timeout configuration",
                "hypotheses": [
                    {
                        "priority": 1,
                        "cause": "Timeout mismatch",
                        "evidence": ["chunk-1"],
                        "checks": ["Compare timeout values"],
                        "expected_result": "Agent timeout is greater than worker timeout",
                    }
                ],
                "missing_information": [],
            },
        )
    )
    agent = TroubleshootingAgent(registry)

    result = await agent.run(
        request_id=uuid4(),
        knowledge_base_id=uuid4(),
        issue="tool timeout",
        principal=Principal(user_id=uuid4()),
        filters=AgentFilters(version="2.0"),
        from_version="1.0",
        to_version="2.0",
    )

    assert [item.tool_name for item in result.tool_executions] == [
        "search_knowledge",
        "get_document_section",
        "compare_versions",
        "build_troubleshooting_plan",
    ]
    assert result.plan.hypotheses[0].priority == 1
    assert len(result.tool_executions) <= 5


class RepairingPlanLlm:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def generate(self, **kwargs: object) -> LLMGeneration:
        self.calls.append(kwargs)
        if len(self.calls) == 1:
            content = '{"summary":"incomplete"}'
        else:
            content = json.dumps(
                {
                    "summary": "Check the upstream reset",
                    "hypotheses": [
                        {
                            "priority": 1,
                            "cause": "Upstream connection reset",
                            "evidence": ["chunk-1"],
                            "checks": ["Check dependency health"],
                            "expected_result": "Dependency is healthy",
                        }
                    ],
                    "missing_information": [],
                }
            )
        return LLMGeneration(
            content=content,
            token_usage={"total_tokens": 10},
            first_token_latency_ms=5,
            total_latency_ms=20,
        )


@pytest.mark.asyncio
async def test_plan_tool_repairs_invalid_json_schema_once_and_aggregates_metadata() -> None:
    llm = RepairingPlanLlm()
    tool = BuildTroubleshootingPlanTool(llm)  # type: ignore[arg-type]
    arguments = tool.args_model.model_validate(
        {"issue": "gateway reset", "evidence": [{"chunk_id": "chunk-1"}]}
    )

    result = await tool.execute(
        arguments,
        ToolContext(
            request_id=uuid4(),
            knowledge_base_id=uuid4(),
            principal=Principal(user_id=uuid4()),
        ),
    )

    assert result["summary"] == "Check the upstream reset"
    assert result["_generation"]["token_usage"] == {"total_tokens": 20}
    assert result["_generation"]["generation_latency_ms"] == 40
    assert len(result["_generation"]["prompt"]["attempts"]) == 2
    assert all(call["json_mode"] is True for call in llm.calls)
