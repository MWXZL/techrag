from functools import lru_cache

from backend.app.db.session import async_session_factory
from backend.app.tracing.service import TraceService


@lru_cache
def get_trace_service() -> TraceService:
    return TraceService(async_session_factory)
