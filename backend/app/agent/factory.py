from functools import lru_cache

from backend.app.agent.audit import ToolCallAuditService
from backend.app.agent.registry import ToolRegistry
from backend.app.agent.runtime import TroubleshootingAgent
from backend.app.agent.tools import (
    BuildTroubleshootingPlanTool,
    CompareVersionsTool,
    GetDocumentSectionTool,
    SearchKnowledgeTool,
)
from backend.app.db.session import async_session_factory
from backend.app.llm.factory import get_llm_client
from backend.app.retrieval.factory import get_retrieval_service


@lru_cache
def get_troubleshooting_agent() -> TroubleshootingAgent:
    retrieval = get_retrieval_service()
    registry = ToolRegistry(
        timeout_seconds=15,
        observer=ToolCallAuditService(async_session_factory),
    )
    registry.register(SearchKnowledgeTool(retrieval))
    registry.register(GetDocumentSectionTool(async_session_factory))
    registry.register(CompareVersionsTool(retrieval))
    registry.register(BuildTroubleshootingPlanTool(get_llm_client()))
    return TroubleshootingAgent(registry, max_tool_calls=5)
