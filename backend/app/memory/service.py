from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.errors import AppError
from backend.app.db.models import ConversationSession, KnowledgeBase, Message
from backend.app.llm.base import LLMClient, generation_result
from backend.app.vectorstore.models import Principal


class ConversationService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        llm_client: LLMClient | None = None,
        compaction_threshold: int = 12,
        recent_messages: int = 6,
    ) -> None:
        self._session_factory = session_factory
        self._llm_client = llm_client
        self._compaction_threshold = compaction_threshold
        self._recent_messages = recent_messages

    async def create(
        self,
        *,
        knowledge_base_id: UUID,
        title: str,
        principal: Principal,
    ) -> ConversationSession:
        async with self._session_factory() as db, db.begin():
            knowledge_base = await db.get(KnowledgeBase, knowledge_base_id)
            if knowledge_base is None:
                raise AppError(
                    code="KNOWLEDGE_BASE_NOT_FOUND",
                    message="knowledge base does not exist",
                    status_code=404,
                )
            if principal.role != "admin" and knowledge_base.owner_id != principal.user_id:
                raise AppError(
                    code="FORBIDDEN", message="knowledge base access denied", status_code=403
                )
            conversation = ConversationSession(
                knowledge_base_id=knowledge_base_id,
                user_id=principal.user_id,
                title=title,
            )
            db.add(conversation)
            await db.flush()
            await db.refresh(conversation)
            return conversation

    async def list(self, principal: Principal) -> list[ConversationSession]:
        async with self._session_factory() as db:
            statement = (
                select(ConversationSession)
                .where(ConversationSession.user_id == principal.user_id)
                .order_by(ConversationSession.updated_at.desc())
            )
            return list(await db.scalars(statement))

    async def get(
        self, session_id: UUID, principal: Principal
    ) -> tuple[ConversationSession, list[Message]]:
        async with self._session_factory() as db:
            conversation = await self._owned_session(db, session_id, principal)
            messages = list(
                await db.scalars(
                    select(Message)
                    .where(Message.session_id == session_id)
                    .order_by(Message.created_at.asc())
                )
            )
            return conversation, messages

    async def recent_context(
        self,
        *,
        session_id: UUID,
        knowledge_base_id: UUID,
        principal: Principal,
        limit: int = 12,
    ) -> list[tuple[str, str]]:
        async with self._session_factory() as db:
            conversation = await self._owned_session(db, session_id, principal)
            if conversation.knowledge_base_id != knowledge_base_id:
                raise AppError(
                    code="SESSION_KNOWLEDGE_BASE_MISMATCH",
                    message="session belongs to a different knowledge base",
                    status_code=409,
                )
            statement = (
                select(Message)
                .where(Message.session_id == session_id)
                .order_by(Message.created_at.desc())
                .limit(limit)
            )
            recent = list(reversed(list(await db.scalars(statement))))
            context = [(message.role, message.content) for message in recent]
            if conversation.summary:
                context.insert(0, ("summary", conversation.summary))
            return context

    async def append_exchange(
        self,
        *,
        session_id: UUID,
        principal: Principal,
        request_id: UUID,
        query: str,
        answer: str,
        citations: list[dict[str, object]],
    ) -> None:
        async with self._session_factory() as db, db.begin():
            conversation = await self._owned_session(db, session_id, principal)
            db.add_all(
                [
                    Message(
                        session_id=session_id,
                        role="user",
                        content=query,
                        citations=[],
                        request_id=request_id,
                    ),
                    Message(
                        session_id=session_id,
                        role="assistant",
                        content=answer,
                        citations=citations,
                        request_id=request_id,
                    ),
                ]
            )
            conversation.updated_at = datetime.now(UTC)
        await self._compact_if_needed(session_id, principal)

    async def delete(self, session_id: UUID, principal: Principal) -> None:
        async with self._session_factory() as db, db.begin():
            await self._owned_session(db, session_id, principal)
            await db.execute(
                delete(ConversationSession).where(ConversationSession.id == session_id)
            )

    async def _compact_if_needed(self, session_id: UUID, principal: Principal) -> None:
        if self._llm_client is None:
            return
        async with self._session_factory() as db:
            conversation = await self._owned_session(db, session_id, principal)
            count = await db.scalar(
                select(func.count(Message.id)).where(Message.session_id == session_id)
            )
            if not count or count <= self._compaction_threshold:
                return
            messages = list(
                await db.scalars(
                    select(Message)
                    .where(Message.session_id == session_id)
                    .order_by(Message.created_at.asc())
                )
            )
            old_messages = messages[: -self._recent_messages]
            previous_summary = conversation.summary
        if not old_messages:
            return
        try:
            summary = generation_result(await self._llm_client.generate(
                system_prompt=(
                    "将技术支持对话压缩为事实摘要。保留问题背景、已确认事实、"
                    "用户决定和未解决事项；不要增加对话中不存在的信息。"
                ),
                user_prompt=build_summary_prompt(previous_summary, old_messages),
            )).content
        except AppError:
            return
        old_ids = [message.id for message in old_messages]
        async with self._session_factory() as db, db.begin():
            conversation = await self._owned_session(db, session_id, principal)
            conversation.summary = summary
            await db.execute(delete(Message).where(Message.id.in_(old_ids)))

    @staticmethod
    async def _owned_session(
        db: AsyncSession,
        session_id: UUID,
        principal: Principal,
    ) -> ConversationSession:
        conversation = await db.get(ConversationSession, session_id)
        if conversation is None:
            raise AppError(
                code="SESSION_NOT_FOUND", message="session does not exist", status_code=404
            )
        if conversation.user_id != principal.user_id:
            raise AppError(code="FORBIDDEN", message="session access denied", status_code=403)
        return conversation


def build_summary_prompt(previous_summary: str | None, messages: list[Message]) -> str:
    existing = previous_summary or "无"
    transcript = "\n".join(f"{message.role}: {message.content}" for message in messages)
    return f"已有摘要：\n{existing}\n\n待压缩对话：\n{transcript}"
