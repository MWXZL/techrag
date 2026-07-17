from typing import Protocol

from pydantic import BaseModel

from backend.app.vectorstore.models import SparseValues


class EmbeddingPair(BaseModel):
    dense: list[float]
    sparse: SparseValues


class EmbeddingProvider(Protocol):
    async def embed_documents(self, texts: list[str]) -> list[EmbeddingPair]: ...

    async def embed_query(self, text: str) -> EmbeddingPair: ...
