from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.config import Settings
from backend.app.core.errors import AppError
from backend.app.db.models import (
    Document,
    EvaluationCaseResult,
    EvaluationRun,
    KnowledgeBase,
)
from backend.app.evaluation.metrics import (
    aggregate_metrics,
    percentile,
    retrieval_case_metrics,
)
from backend.app.evaluation.models import EvaluationCase, EvaluationRunInput
from backend.app.retrieval.service import RetrievalService
from backend.app.vectorstore.models import Principal, RetrievalFilters, SearchHit


class EvaluationService:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        retrieval_service: RetrievalService,
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._retrieval = retrieval_service
        self._settings = settings

    async def run(
        self, data: EvaluationRunInput, principal: Principal
    ) -> tuple[EvaluationRun, list[EvaluationCaseResult]]:
        run = await self._create_run(data, principal)
        results: list[EvaluationCaseResult] = []
        for case in data.cases:
            results.append(await self._run_case(run.id, data, case, principal))
        metrics = _aggregate_run_metrics(results)
        async with self._session_factory() as db, db.begin():
            stored = await db.get(EvaluationRun, run.id, with_for_update=True)
            if stored is None:
                raise RuntimeError("evaluation run disappeared")
            stored.status = "completed"
            stored.completed_count = len(results)
            stored.metrics = metrics
        return await self.get(run.id, principal)

    async def get(
        self, run_id: UUID, principal: Principal
    ) -> tuple[EvaluationRun, list[EvaluationCaseResult]]:
        async with self._session_factory() as db:
            run = await db.get(EvaluationRun, run_id)
            if run is None:
                raise AppError(
                    code="EVALUATION_RUN_NOT_FOUND",
                    message="evaluation run does not exist",
                    status_code=404,
                )
            if run.user_id != principal.user_id:
                raise AppError(
                    code="FORBIDDEN", message="evaluation access denied", status_code=403
                )
            results = list(
                await db.scalars(
                    select(EvaluationCaseResult)
                    .where(EvaluationCaseResult.run_id == run_id)
                    .order_by(EvaluationCaseResult.case_id)
                )
            )
            return run, results

    async def list_recent(self, principal: Principal, limit: int = 50) -> list[EvaluationRun]:
        async with self._session_factory() as db:
            return list(
                await db.scalars(
                    select(EvaluationRun)
                    .where(EvaluationRun.user_id == principal.user_id)
                    .order_by(EvaluationRun.created_at.desc())
                    .limit(limit)
                )
            )

    async def _create_run(self, data: EvaluationRunInput, principal: Principal) -> EvaluationRun:
        async with self._session_factory() as db, db.begin():
            knowledge_base = await db.get(KnowledgeBase, data.knowledge_base_id)
            if knowledge_base is None:
                raise AppError(
                    code="KNOWLEDGE_BASE_NOT_FOUND",
                    message="knowledge base does not exist",
                    status_code=404,
                )
            run = EvaluationRun(
                user_id=principal.user_id,
                knowledge_base_id=data.knowledge_base_id,
                name=data.name,
                mode=data.mode,
                status="running",
                case_count=len(data.cases),
                completed_count=0,
                configuration={
                    "candidate_limit": data.candidate_limit,
                    "top_k": data.top_k,
                    "dense_embedding_model": self._settings.dense_embedding_model,
                    "sparse_embedding_model": self._settings.sparse_embedding_model,
                    "reranker_model": self._settings.reranker_model,
                    "app_version": self._settings.app_version,
                    "index_document_count": (
                        await db.scalar(
                            select(func.count(Document.id)).where(
                                Document.knowledge_base_id == data.knowledge_base_id
                            )
                        )
                    )
                    or 0,
                    "index_updated_at": str(
                        await db.scalar(
                            select(func.max(Document.updated_at)).where(
                                Document.knowledge_base_id == data.knowledge_base_id
                            )
                        )
                        or ""
                    ),
                },
                metrics={},
            )
            db.add(run)
            await db.flush()
            await db.refresh(run)
            return run

    async def _run_case(
        self,
        run_id: UUID,
        run_input: EvaluationRunInput,
        case: EvaluationCase,
        principal: Principal,
    ) -> EvaluationCaseResult:
        hits: list[SearchHit] = []
        latency_ms: float | None = None
        error_code: str | None = None
        try:
            disable_metadata = run_input.mode == "hybrid_no_metadata_filter"
            hits, latency_ms = await self._retrieval.search(
                knowledge_base_id=run_input.knowledge_base_id,
                query=case.question,
                principal=principal,
                filters=(
                    RetrievalFilters(status=None)
                    if disable_metadata
                    else RetrievalFilters(**case.filters.model_dump())
                ),
                candidate_limit=run_input.candidate_limit,
                limit=run_input.top_k,
                mode="hybrid" if disable_metadata else run_input.mode,
            )
        except AppError as error:
            error_code = error.code
        except Exception as error:
            error_code = type(error).__name__

        retrieved_ids = [str(hit.chunk_id) for hit in hits]
        relevant_ids = [str(value) for value in case.relevant_chunk_ids]
        forbidden_ids = {str(value) for value in case.forbidden_chunk_ids}
        metrics: dict[str, Any] = retrieval_case_metrics(relevant_ids, retrieved_ids)
        metrics["filter_correct"] = _filters_match(hits, case.filters.model_dump())
        metrics["acl_violation_count"] = len(forbidden_ids.intersection(retrieved_ids))
        if case.should_abstain:
            metrics["abstention_correct"] = not retrieved_ids

        result = EvaluationCaseResult(
            run_id=run_id,
            case_id=case.id,
            category=case.category,
            question=case.question,
            relevant_chunk_ids=relevant_ids,
            retrieved_chunk_ids=retrieved_ids,
            case_metrics=metrics,
            latency_ms=latency_ms,
            error_code=error_code,
        )
        async with self._session_factory() as db, db.begin():
            db.add(result)
            await db.flush()
            await db.refresh(result)
        return result


def _filters_match(hits: list[SearchHit], filters: dict[str, Any]) -> bool:
    active = {key: value for key, value in filters.items() if value is not None}
    return all(all(hit.payload.get(key) == value for key, value in active.items()) for hit in hits)


def _aggregate_run_metrics(results: list[EvaluationCaseResult]) -> dict[str, Any]:
    case_metrics = [result.case_metrics for result in results if result.error_code is None]
    metrics: dict[str, Any] = aggregate_metrics(case_metrics)
    if "filter_correct" in metrics:
        metrics["filter_accuracy"] = metrics.pop("filter_correct")
    if "abstention_correct" in metrics:
        metrics["abstention_accuracy"] = metrics.pop("abstention_correct")
    latencies = [result.latency_ms for result in results if result.latency_ms is not None]
    metrics.update(
        {
            "latency_mean_ms": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
            "latency_p50_ms": percentile(latencies, 0.5),
            "latency_p95_ms": percentile(latencies, 0.95),
            "acl_violation_count": sum(
                int(result.case_metrics.get("acl_violation_count", 0)) for result in results
            ),
            "error_count": sum(result.error_code is not None for result in results),
        }
    )
    return metrics
