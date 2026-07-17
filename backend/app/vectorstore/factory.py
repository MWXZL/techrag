from functools import lru_cache

from qdrant_client import AsyncQdrantClient

from backend.app.core.config import get_settings
from backend.app.vectorstore.qdrant import QdrantVectorStore


@lru_cache
def get_qdrant_client() -> AsyncQdrantClient:
    settings = get_settings()
    return AsyncQdrantClient(
        url=str(settings.qdrant_url),
        api_key=settings.qdrant_api_key or None,
        timeout=10,
    )


@lru_cache
def get_vector_store() -> QdrantVectorStore:
    settings = get_settings()
    return QdrantVectorStore(
        get_qdrant_client(),
        collection_name=settings.qdrant_collection,
        dense_vector_size=settings.dense_vector_size,
    )
