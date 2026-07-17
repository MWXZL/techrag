from typing import Protocol

from backend.app.vectorstore.models import SearchHit


class Reranker(Protocol):
    async def rerank(self, *, query: str, hits: list[SearchHit], limit: int) -> list[SearchHit]: ...


class NoOpReranker:
    async def rerank(self, *, query: str, hits: list[SearchHit], limit: int) -> list[SearchHit]:
        del query
        return hits[:limit]
