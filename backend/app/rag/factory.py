from functools import lru_cache

from backend.app.core.config import get_settings
from backend.app.llm.factory import get_llm_client
from backend.app.rag.service import RagService
from backend.app.retrieval.factory import get_retrieval_service


@lru_cache
def get_rag_service() -> RagService:
    settings = get_settings()
    return RagService(
        retrieval_service=get_retrieval_service(),
        llm_client=get_llm_client(),
        max_context_chars=settings.rag_context_max_chars,
        max_context_chunks=settings.rag_context_max_chunks,
    )
