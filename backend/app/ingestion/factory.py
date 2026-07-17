from functools import lru_cache

from backend.app.core.config import get_settings
from backend.app.db.session import async_session_factory
from backend.app.embedding.factory import get_embedding_provider
from backend.app.ingestion.chunker import HeadingAwareChunker
from backend.app.ingestion.parsers import ParserRegistry
from backend.app.ingestion.pipeline import IngestionPipeline
from backend.app.ingestion.repository import SqlAlchemyIngestionRepository
from backend.app.vectorstore.factory import get_vector_store


@lru_cache
def get_ingestion_pipeline() -> IngestionPipeline:
    settings = get_settings()
    return IngestionPipeline(
        parsers=ParserRegistry(),
        chunker=HeadingAwareChunker(
            target_tokens=settings.chunk_target_tokens,
            max_tokens=settings.chunk_max_tokens,
            overlap_tokens=settings.chunk_overlap_tokens,
        ),
        repository=SqlAlchemyIngestionRepository(async_session_factory),
        embedding_provider=get_embedding_provider(),
        vector_store=get_vector_store(),
    )
