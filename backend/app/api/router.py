from fastapi import APIRouter

from backend.app.api.agent import router as agent_router
from backend.app.api.chat import router as chat_router
from backend.app.api.documents import router as documents_router
from backend.app.api.evaluations import router as evaluations_router
from backend.app.api.health import router as health_router
from backend.app.api.ingestion_jobs import router as ingestion_jobs_router
from backend.app.api.knowledge_bases import router as knowledge_bases_router
from backend.app.api.retrieval import router as retrieval_router
from backend.app.api.sessions import router as sessions_router
from backend.app.api.traces import router as traces_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(ingestion_jobs_router)
api_router.include_router(knowledge_bases_router)
api_router.include_router(documents_router)
api_router.include_router(retrieval_router)
api_router.include_router(chat_router)
api_router.include_router(sessions_router)
api_router.include_router(traces_router)
api_router.include_router(agent_router)
api_router.include_router(evaluations_router)

# LangGraph 并排版本（/api/v2）。LangGraph 缺失时降级，仅注册主线 v1。
try:
    from backend.langchain_app.api import router as langchain_router

    api_router.include_router(langchain_router)
except ImportError:  # pragma: no cover - langgraph 未安装时的降级路径
    pass
