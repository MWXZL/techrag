from functools import lru_cache
from typing import Literal
from uuid import UUID

from pydantic import AnyHttpUrl, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="TECHRAG_",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "TechRAG"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql+asyncpg://techrag:techrag@localhost:5432/techrag"
    qdrant_url: AnyHttpUrl = AnyHttpUrl("http://localhost:6333")
    qdrant_api_key: str | None = None
    qdrant_collection: str = "techrag_chunks"
    dense_embedding_model: str = "BAAI/bge-small-zh-v1.5"
    sparse_embedding_model: str = "Qdrant/bm25"
    embedding_cache_dir: str = ".model-cache"
    dense_vector_size: int = Field(default=512, gt=0)
    reranker_enabled: bool = True
    reranker_model: str = "ms-marco-MultiBERT-L-12"
    reranker_cache_dir: str = ".reranker-cache"
    reranker_max_length: int = Field(default=512, ge=64, le=2048)
    llm_api_key: str | None = None
    llm_base_url: AnyHttpUrl = AnyHttpUrl("https://api.deepseek.com")
    llm_model: str = "deepseek-chat"
    llm_timeout_seconds: float = Field(default=45.0, gt=0, le=180)
    llm_max_tokens: int = Field(default=1200, ge=128, le=8192)
    rag_context_max_chars: int = Field(default=24000, ge=2000, le=100000)
    rag_context_max_chunks: int = Field(default=8, ge=1, le=20)
    memory_compaction_threshold: int = Field(default=12, ge=6, le=100)
    memory_recent_messages: int = Field(default=6, ge=2, le=50)
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    readiness_timeout_seconds: float = Field(default=2.0, gt=0, le=10)
    max_upload_bytes: int = Field(default=20 * 1024 * 1024, gt=0)
    chunk_target_tokens: int = Field(default=550, ge=100, le=2000)
    chunk_max_tokens: int = Field(default=800, ge=100, le=4000)
    chunk_overlap_tokens: int = Field(default=100, ge=0, le=1000)
    jwt_secret: str = "development-only-change-me-32-bytes-minimum"
    jwt_algorithm: str = "HS256"
    development_user_id: UUID = UUID("00000000-0000-0000-0000-000000000001")


@lru_cache
def get_settings() -> Settings:
    return Settings()
