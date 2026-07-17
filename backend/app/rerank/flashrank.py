import asyncio
from threading import Lock
from typing import Any

from flashrank import Ranker, RerankRequest

from backend.app.vectorstore.models import SearchHit


class FlashRankReranker:
    def __init__(
        self,
        *,
        model_name: str,
        cache_dir: str,
        max_length: int = 512,
    ) -> None:
        self._model_name = model_name
        self._cache_dir = cache_dir
        self._max_length = max_length
        self._ranker: Ranker | None = None
        self._model_lock = Lock()

    async def rerank(self, *, query: str, hits: list[SearchHit], limit: int) -> list[SearchHit]:
        if not hits:
            return []
        return await asyncio.to_thread(self._rerank_sync, query, hits, limit)

    def _rerank_sync(self, query: str, hits: list[SearchHit], limit: int) -> list[SearchHit]:
        ranker = self._get_ranker()
        passages = [
            {
                "id": index,
                "text": _passage_text(hit.payload),
                "meta": {"index": index},
            }
            for index, hit in enumerate(hits)
        ]
        ranked = ranker.rerank(RerankRequest(query=query, passages=passages))
        results = []
        for item in ranked[:limit]:
            original = hits[int(item["id"])]
            rerank_score = float(item["score"])
            results.append(
                original.model_copy(update={"score": rerank_score, "rerank_score": rerank_score})
            )
        return results

    def _get_ranker(self) -> Ranker:
        with self._model_lock:
            if self._ranker is None:
                self._ranker = Ranker(
                    model_name=self._model_name,
                    cache_dir=self._cache_dir,
                    max_length=self._max_length,
                    log_level="WARNING",
                )
        return self._ranker


def _passage_text(payload: dict[str, Any]) -> str:
    title = str(payload.get("title", ""))
    heading_path = " > ".join(str(value) for value in payload.get("heading_path", []))
    content = str(payload.get("content", ""))
    return "\n".join(value for value in (title, heading_path, content) if value)
