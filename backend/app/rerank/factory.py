from functools import lru_cache

from backend.app.core.config import get_settings
from backend.app.rerank.base import NoOpReranker, Reranker
from backend.app.rerank.flashrank import FlashRankReranker


@lru_cache
def get_reranker() -> Reranker:
    settings = get_settings()
    if not settings.reranker_enabled:
        return NoOpReranker()
    return FlashRankReranker(
        model_name=settings.reranker_model,
        cache_dir=settings.reranker_cache_dir,
        max_length=settings.reranker_max_length,
    )
