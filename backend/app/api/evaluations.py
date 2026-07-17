from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from backend.app.core.security import get_current_principal
from backend.app.evaluation.factory import get_evaluation_service
from backend.app.evaluation.service import EvaluationService
from backend.app.schemas.evaluation import (
    EvaluationCaseResultResponse,
    EvaluationRunRequest,
    EvaluationRunResponse,
)
from backend.app.vectorstore.models import Principal

router = APIRouter(prefix="/api/v1/evaluations", tags=["evaluations"])


@router.get("/runs", response_model=list[EvaluationRunResponse])
async def list_evaluations(
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[EvaluationService, Depends(get_evaluation_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[EvaluationRunResponse]:
    return [_response(run, []) for run in await service.list_recent(principal, limit)]


@router.post("/runs", response_model=EvaluationRunResponse)
async def run_evaluation(
    body: EvaluationRunRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[EvaluationService, Depends(get_evaluation_service)],
) -> EvaluationRunResponse:
    run, results = await service.run(body, principal)
    return _response(run, results)


@router.get("/runs/{run_id}", response_model=EvaluationRunResponse)
async def get_evaluation(
    run_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[EvaluationService, Depends(get_evaluation_service)],
) -> EvaluationRunResponse:
    run, results = await service.get(run_id, principal)
    return _response(run, results)


def _response(run: object, results: list[object]) -> EvaluationRunResponse:
    payload = EvaluationRunResponse.model_validate(run, from_attributes=True).model_dump()
    payload["results"] = [EvaluationCaseResultResponse.model_validate(item) for item in results]
    return EvaluationRunResponse.model_validate(payload)
