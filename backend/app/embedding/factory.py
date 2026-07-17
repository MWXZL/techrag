from functools import lru_cache

from backend.app.core.config import get_settings
from backend.app.embedding.fastembed import FastEmbedProvider


@lru_cache
def get_embedding_provider() -> FastEmbedProvider:
    settings = get_settings()
    return FastEmbedProvider(
        dense_model_name=settings.dense_embedding_model,
        sparse_model_name=settings.sparse_embedding_model,
        cache_dir=settings.embedding_cache_dir,
    )
