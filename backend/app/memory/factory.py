from functools import lru_cache

from backend.app.core.config import get_settings
from backend.app.db.session import async_session_factory
from backend.app.llm.factory import get_llm_client
from backend.app.memory.service import ConversationService


@lru_cache
def get_conversation_service() -> ConversationService:
    settings = get_settings()
    return ConversationService(
        async_session_factory,
        llm_client=get_llm_client(),
        compaction_threshold=settings.memory_compaction_threshold,
        recent_messages=settings.memory_recent_messages,
    )
