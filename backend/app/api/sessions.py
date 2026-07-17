from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from backend.app.core.security import get_current_principal
from backend.app.memory.factory import get_conversation_service
from backend.app.memory.service import ConversationService
from backend.app.schemas.session import (
    MessageResponse,
    SessionCreate,
    SessionDetailResponse,
    SessionResponse,
)
from backend.app.vectorstore.models import Principal

router = APIRouter(prefix="/api/v1/sessions", tags=["sessions"])


@router.post("", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    body: SessionCreate,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> SessionResponse:
    conversation = await service.create(
        knowledge_base_id=body.knowledge_base_id,
        title=body.title,
        principal=principal,
    )
    return SessionResponse.model_validate(conversation)


@router.get("", response_model=list[SessionResponse])
async def list_sessions(
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> list[SessionResponse]:
    return [SessionResponse.model_validate(item) for item in await service.list(principal)]


@router.get("/{session_id}", response_model=SessionDetailResponse)
async def get_session(
    session_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> SessionDetailResponse:
    conversation, messages = await service.get(session_id, principal)
    return SessionDetailResponse(
        **SessionResponse.model_validate(conversation).model_dump(),
        messages=[MessageResponse.model_validate(item) for item in messages],
    )


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: UUID,
    principal: Annotated[Principal, Depends(get_current_principal)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> Response:
    await service.delete(session_id, principal)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
