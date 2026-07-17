from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings, get_settings
from backend.app.core.security import get_current_principal
from backend.app.db.models import KnowledgeBase
from backend.app.db.session import get_db_session
from backend.app.schemas.knowledge_base import KnowledgeBaseCreate, KnowledgeBaseResponse
from backend.app.vectorstore.models import Principal

router = APIRouter(prefix="/api/v1/knowledge-bases", tags=["knowledge-bases"])


@router.post("", response_model=KnowledgeBaseResponse, status_code=status.HTTP_201_CREATED)
async def create_knowledge_base(
    body: KnowledgeBaseCreate,
    principal: Annotated[Principal, Depends(get_current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> KnowledgeBase:
    knowledge_base = KnowledgeBase(
        name=body.name,
        description=body.description,
        embedding_model=settings.dense_embedding_model,
        owner_id=principal.user_id,
    )
    session.add(knowledge_base)
    await session.commit()
    await session.refresh(knowledge_base)
    return knowledge_base


@router.get("", response_model=list[KnowledgeBaseResponse])
async def list_knowledge_bases(
    principal: Annotated[Principal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[KnowledgeBase]:
    statement = select(KnowledgeBase).order_by(KnowledgeBase.created_at.desc())
    if principal.role != "admin":
        statement = statement.where(KnowledgeBase.owner_id == principal.user_id)
    return list(await session.scalars(statement))
