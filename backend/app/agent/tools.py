import json
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.agent.models import ToolContext, TroubleshootingPlan
from backend.app.core.errors import AppError
from backend.app.db.models import Chunk, Document, DocumentPermission
from backend.app.llm.base import LLMClient, LLMGeneration, generation_result
from backend.app.retrieval.service import RetrievalService
from backend.app.vectorstore.models import RetrievalFilters, SearchHit


class SearchKnowledgeArgs(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    filters: dict[str, str | None] = Field(default_factory=dict)
    top_k: int = Field(default=8, ge=1, le=20)


class SearchKnowledgeTool:
    name = "search_knowledge"
    args_model = SearchKnowledgeArgs

    def __init__(self, retrieval_service: RetrievalService) -> None:
        self._retrieval = retrieval_service

    async def execute(self, arguments: BaseModel, context: ToolContext) -> dict[str, Any]:
        args = SearchKnowledgeArgs.model_validate(arguments)
        hits, latency_ms = await self._retrieval.search(
            knowledge_base_id=context.knowledge_base_id,
            query=args.query,
            principal=context.principal,
            filters=RetrievalFilters(**args.filters),
            candidate_limit=20,
            limit=args.top_k,
        )
        return {"hits": [_hit_data(hit) for hit in hits], "latency_ms": latency_ms}


class GetDocumentSectionArgs(BaseModel):
    document_id: UUID
    ordinal: int = Field(ge=0)
    window: int = Field(default=1, ge=0, le=3)


class GetDocumentSectionTool:
    name = "get_document_section"
    args_model = GetDocumentSectionArgs

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def execute(self, arguments: BaseModel, context: ToolContext) -> dict[str, Any]:
        args = GetDocumentSectionArgs.model_validate(arguments)
        async with self._session_factory() as db:
            document = await db.get(Document, args.document_id)
            if document is None or document.knowledge_base_id != context.knowledge_base_id:
                raise AppError(
                    code="DOCUMENT_NOT_FOUND", message="document does not exist", status_code=404
                )
            if not await _can_read_document(db, document, context):
                raise AppError(code="FORBIDDEN", message="document access denied", status_code=403)
            chunks = list(
                await db.scalars(
                    select(Chunk)
                    .where(
                        Chunk.document_id == document.id,
                        Chunk.ordinal >= max(0, args.ordinal - args.window),
                        Chunk.ordinal <= args.ordinal + args.window,
                    )
                    .order_by(Chunk.ordinal)
                )
            )
        return {
            "document_id": str(document.id),
            "title": document.title,
            "sections": [
                {
                    "chunk_id": str(chunk.id),
                    "ordinal": chunk.ordinal,
                    "heading_path": chunk.heading_path,
                    "content": chunk.content,
                }
                for chunk in chunks
            ],
        }


class CompareVersionsArgs(BaseModel):
    topic: str = Field(min_length=1, max_length=2000)
    from_version: str = Field(min_length=1, max_length=80)
    to_version: str = Field(min_length=1, max_length=80)
    project: str | None = None
    module: str | None = None


class CompareVersionsTool:
    name = "compare_versions"
    args_model = CompareVersionsArgs

    def __init__(self, retrieval_service: RetrievalService) -> None:
        self._retrieval = retrieval_service

    async def execute(self, arguments: BaseModel, context: ToolContext) -> dict[str, Any]:
        args = CompareVersionsArgs.model_validate(arguments)
        results: dict[str, Any] = {}
        for version in (args.from_version, args.to_version):
            hits, _ = await self._retrieval.search(
                knowledge_base_id=context.knowledge_base_id,
                query=args.topic,
                principal=context.principal,
                filters=RetrievalFilters(
                    project=args.project,
                    module=args.module,
                    version=version,
                ),
                candidate_limit=20,
                limit=5,
            )
            results[version] = [_hit_data(hit) for hit in hits]
        return {"topic": args.topic, "versions": results}


class BuildTroubleshootingPlanArgs(BaseModel):
    issue: str = Field(min_length=1, max_length=4000)
    evidence: list[dict[str, Any]] = Field(min_length=1, max_length=30)


class BuildTroubleshootingPlanTool:
    name = "build_troubleshooting_plan"
    args_model = BuildTroubleshootingPlanArgs

    def __init__(self, llm_client: LLMClient) -> None:
        self._llm = llm_client

    async def execute(self, arguments: BaseModel, context: ToolContext) -> dict[str, Any]:
        del context
        args = BuildTroubleshootingPlanArgs.model_validate(arguments)
        schema = TroubleshootingPlan.model_json_schema()
        system_prompt = (
            "你是技术排障规划器。只能依据给定证据生成 JSON。不得输出 Markdown。"
            "输出必须严格满足以下 JSON Schema："
            f"{json.dumps(schema, ensure_ascii=False)}"
        )
        user_prompt = f"问题：{args.issue}\n证据：{json.dumps(args.evidence, ensure_ascii=False)}"
        generation = generation_result(
            await self._llm.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                json_mode=True,
            )
        )
        attempts = [
            {"purpose": "troubleshooting_plan", "system": system_prompt, "user": user_prompt}
        ]
        generations = [generation]
        try:
            plan = _parse_plan(generation.content)
        except (json.JSONDecodeError, ValidationError) as first_error:
            repair_prompt = (
                f"原始问题：{args.issue}\nJSON Schema：{json.dumps(schema, ensure_ascii=False)}\n"
                f"校验错误：{first_error}\n待修复输出：{generation.content}\n"
                "只返回修复后的 JSON 对象。"
            )
            attempts.append(
                {
                    "purpose": "troubleshooting_plan_repair",
                    "system": system_prompt,
                    "user": repair_prompt,
                }
            )
            repair = generation_result(
                await self._llm.generate(
                    system_prompt=system_prompt,
                    user_prompt=repair_prompt,
                    json_mode=True,
                )
            )
            generations.append(repair)
            try:
                plan = _parse_plan(repair.content)
            except (json.JSONDecodeError, ValidationError) as error:
                metadata = _generation_metadata(attempts, generations)
                app_error = AppError(
                    code="INVALID_TROUBLESHOOTING_PLAN",
                    message="LLM returned an invalid troubleshooting plan after one repair",
                    status_code=502,
                    retryable=True,
                    details={"validation_error": str(error)[:2000]},
                )
                app_error.tool_result = {
                    "raw_response": repair.content[:8000],
                    "generation": metadata,
                }
                app_error.trace_prompt = metadata["prompt"]
                app_error.trace_token_usage = metadata["token_usage"]
                app_error.trace_generation_latency_ms = metadata["generation_latency_ms"]
                app_error.trace_first_token_latency_ms = metadata["first_token_latency_ms"]
                raise app_error from error

        result = plan.model_dump(mode="json")
        result["_generation"] = _generation_metadata(attempts, generations)
        return result


def _parse_plan(content: str) -> TroubleshootingPlan:
    return TroubleshootingPlan.model_validate(json.loads(_strip_fence(content)))


def _generation_metadata(
    attempts: list[dict[str, str]], generations: list[LLMGeneration]
) -> dict[str, Any]:
    token_usage: dict[str, int] = {}
    total_latency_ms = 0.0
    for generation in generations:
        for key, value in generation.token_usage.items():
            token_usage[key] = token_usage.get(key, 0) + value
        total_latency_ms += generation.total_latency_ms or 0
    return {
        "prompt": {"attempts": attempts},
        "token_usage": token_usage,
        "generation_latency_ms": total_latency_ms or None,
        "first_token_latency_ms": generations[0].first_token_latency_ms,
    }


async def _can_read_document(db: AsyncSession, document: Document, context: ToolContext) -> bool:
    principal = context.principal
    if principal.role == "admin" or document.visibility == "public":
        return True
    if document.owner_id == principal.user_id:
        return True
    if not principal.group_ids:
        return False
    allowed_groups = set(
        await db.scalars(
            select(DocumentPermission.group_id).where(DocumentPermission.document_id == document.id)
        )
    )
    return bool(allowed_groups.intersection(principal.group_ids))


def _hit_data(hit: SearchHit) -> dict[str, Any]:
    return {
        "chunk_id": str(hit.chunk_id),
        "document_id": str(hit.document_id),
        "ordinal": int(hit.payload.get("ordinal", 0)),
        "title": str(hit.payload.get("title", "")),
        "heading_path": hit.payload.get("heading_path", []),
        "content": str(hit.payload.get("content", "")),
        "retrieval_score": hit.retrieval_score,
        "rerank_score": hit.rerank_score,
    }


def _strip_fence(value: str) -> str:
    text = value.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        return "\n".join(lines[1:-1]).strip()
    return text
