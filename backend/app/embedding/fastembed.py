import asyncio
from threading import Lock

from fastembed import SparseTextEmbedding, TextEmbedding

from backend.app.embedding.base import EmbeddingPair
from backend.app.vectorstore.models import SparseValues


class FastEmbedProvider:
    def __init__(
        self,
        *,
        dense_model_name: str,
        sparse_model_name: str,
        cache_dir: str,
    ) -> None:
        self._dense_model_name = dense_model_name
        self._sparse_model_name = sparse_model_name
        self._cache_dir = cache_dir
        self._dense_model: TextEmbedding | None = None
        self._sparse_model: SparseTextEmbedding | None = None
        self._model_lock = Lock()

    async def embed_documents(self, texts: list[str]) -> list[EmbeddingPair]:
        if not texts:
            return []
        return await asyncio.to_thread(self._embed_sync, texts)

    async def embed_query(self, text: str) -> EmbeddingPair:
        results = await asyncio.to_thread(self._embed_sync, [text])
        return results[0]

    def _embed_sync(self, texts: list[str]) -> list[EmbeddingPair]:
        dense_model, sparse_model = self._get_models()
        dense_vectors = list(dense_model.embed(texts))
        sparse_vectors = list(sparse_model.embed(texts))
        if len(dense_vectors) != len(texts) or len(sparse_vectors) != len(texts):
            raise RuntimeError("embedding provider returned an unexpected result count")
        return [
            EmbeddingPair(
                dense=dense.tolist(),
                sparse=SparseValues(
                    indices=sparse.indices.tolist(),
                    values=sparse.values.tolist(),
                ),
            )
            for dense, sparse in zip(dense_vectors, sparse_vectors, strict=True)
        ]

    def _get_models(self) -> tuple[TextEmbedding, SparseTextEmbedding]:
        with self._model_lock:
            if self._dense_model is None:
                self._dense_model = TextEmbedding(
                    model_name=self._dense_model_name,
                    cache_dir=self._cache_dir,
                    lazy_load=True,
                )
            if self._sparse_model is None:
                self._sparse_model = SparseTextEmbedding(
                    model_name=self._sparse_model_name,
                    cache_dir=self._cache_dir,
                    lazy_load=True,
                )
        return self._dense_model, self._sparse_model
