from functools import lru_cache

from backend.app.core.config import get_settings
from backend.app.db.session import async_session_factory
from backend.app.evaluation.service import EvaluationService
from backend.app.retrieval.factory import get_retrieval_service


@lru_cache
def get_evaluation_service() -> EvaluationService:
    return EvaluationService(
        session_factory=async_session_factory,
        retrieval_service=get_retrieval_service(),
        settings=get_settings(),
    )
