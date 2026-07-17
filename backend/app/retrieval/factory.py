from functools import lru_cache

from backend.app.embedding.factory import get_embedding_provider
from backend.app.rerank.factory import get_reranker
from backend.app.retrieval.service import RetrievalService
from backend.app.vectorstore.factory import get_vector_store


@lru_cache
def get_retrieval_service() -> RetrievalService:
    return RetrievalService(
        embedding_provider=get_embedding_provider(),
        vector_store=get_vector_store(),
        reranker=get_reranker(),
    )
