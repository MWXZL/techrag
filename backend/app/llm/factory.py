from functools import lru_cache

from backend.app.core.config import get_settings
from backend.app.llm.openai_compatible import OpenAICompatibleClient


@lru_cache
def get_llm_client() -> OpenAICompatibleClient:
    settings = get_settings()
    return OpenAICompatibleClient(
        api_key=settings.llm_api_key or None,
        base_url=str(settings.llm_base_url),
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
        max_tokens=settings.llm_max_tokens,
    )
