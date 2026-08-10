"""LangGraph 版工厂：复用现有检索/LLM/审计装配，构建并排版本的服务。"""
from __future__ import annotations

from functools import lru_cache

from backend.app.agent.audit import ToolCallAuditService
from backend.app.agent.registry import ToolRegistry
from backend.app.agent.tools import (
    BuildTroubleshootingPlanTool,
    CompareVersionsTool,
    GetDocumentSectionTool,
    SearchKnowledgeTool,
)
from backend.app.db.session import async_session_factory
from backend.app.llm.factory import get_llm_client
from backend.app.retrieval.factory import get_retrieval_service
from backend.langchain_app.agent.graph import AgentDeps
from backend.langchain_app.agent.service import LangGraphAgent
from backend.langchain_app.rag.graph import RagDeps
from backend.langchain_app.rag.service import LangGraphRagService

__all__ = ["get_langgraph_rag_service", "get_langgraph_agent"]


@lru_cache
def get_langgraph_rag_service() -> LangGraphRagService:
    deps = RagDeps(
        retrieval_service=get_retrieval_service(),
        llm_client=get_llm_client(),
    )
    return LangGraphRagService(deps)


@lru_cache
def get_langgraph_agent() -> LangGraphAgent:
    retrieval = get_retrieval_service()
    registry = ToolRegistry(
        timeout_seconds=15,
        observer=ToolCallAuditService(async_session_factory),
    )
    registry.register(SearchKnowledgeTool(retrieval))
    registry.register(GetDocumentSectionTool(async_session_factory))
    registry.register(CompareVersionsTool(retrieval))
    registry.register(BuildTroubleshootingPlanTool(get_llm_client()))
    deps = AgentDeps(registry=registry)
    return LangGraphAgent(deps)
