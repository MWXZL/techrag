import re
from uuid import UUID

from backend.app.core.errors import AppError
from backend.app.llm.base import LLMClient, LLMGeneration, generation_result
from backend.app.rag.models import Citation, RagResult
from backend.app.retrieval.service import RetrievalService
from backend.app.vectorstore.models import Principal, RetrievalFilters, SearchHit

CITATION_PATTERN = re.compile(r"\[(\d+)]")
REFUSAL_ANSWER = "知识库中没有足够依据回答这个问题。请补充相关技术文档或缩小问题范围。"
SYSTEM_PROMPT = """你是技术知识库助手。严格遵守以下规则：
1. 只能根据用户消息中提供的证据回答，不使用证据外的事实。
2. 每个关键结论后必须使用 [1]、[2] 形式标注支持该结论的证据。
3. 不得引用不存在的编号，不得把推测写成事实。
4. 证据存在冲突时，明确指出冲突及对应来源。
5. 证据不足时，只回答资料不足，不编造解决方案。
回答使用与用户问题相同的语言。"""


class RagService:
    def __init__(
        self,
        *,
        retrieval_service: RetrievalService,
        llm_client: LLMClient,
        max_context_chars: int = 24000,
        max_context_chunks: int = 8,
    ) -> None:
        self._retrieval_service = retrieval_service
        self._llm_client = llm_client
        self._max_context_chars = max_context_chars
        self._max_context_chunks = max_context_chunks

    async def answer(
        self,
        *,
        knowledge_base_id: UUID,
        query: str,
        principal: Principal,
        filters: RetrievalFilters,
        candidate_limit: int = 20,
        top_k: int = 6,
        score_threshold: float | None = None,
        history: list[tuple[str, str]] | None = None,
    ) -> RagResult:
        retrieval_query = _rewrite_query(query, history or [])
        hits, latency_ms = await self._retrieval_service.search(
            knowledge_base_id=knowledge_base_id,
            query=retrieval_query,
            principal=principal,
            filters=filters,
            candidate_limit=candidate_limit,
            limit=top_k,
            score_threshold=score_threshold,
            expand_adjacent=True,
            capture_stages=True,
        )
        if not hits:
            return RagResult(
                answer=REFUSAL_ANSWER,
                citations=[],
                abstained=True,
                retrieval_latency_ms=latency_ms,
                rewritten_query=retrieval_query if retrieval_query != query else None,
                retrieval_hits=[],
            )

        hits = _select_context_hits(
            hits,
            max_chars=self._max_context_chars,
            max_chunks=self._max_context_chunks,
        )

        evidence = _build_evidence(hits)
        conversation = _build_history(history or [])
        user_prompt = f"对话上下文：\n{conversation}\n\n问题：\n{query}\n\n证据：\n{evidence}"
        prompt_attempts: list[dict[str, str]] = [
            {"purpose": "answer", "system": SYSTEM_PROMPT, "user": user_prompt}
        ]
        token_usage: dict[str, int] = {}
        generation_latency_ms = 0.0
        first_token_latency_ms: float | None = None
        try:
            generation = generation_result(
                await self._llm_client.generate(
                system_prompt=SYSTEM_PROMPT,
                user_prompt=user_prompt,
                )
            )
            answer = generation.content
            token_usage = _merge_token_usage(token_usage, generation.token_usage)
            generation_latency_ms += generation.total_latency_ms or 0
            first_token_latency_ms = generation.first_token_latency_ms
            citation_ids = _valid_citation_ids(answer, len(hits))
            if not citation_ids:
                repair_prompt = _citation_repair_prompt(answer, evidence, query)
                prompt_attempts.append(
                    {"purpose": "citation_repair", "system": SYSTEM_PROMPT, "user": repair_prompt}
                )
                repair = await self._repair_citations(repair_prompt)
                answer = repair.content
                token_usage = _merge_token_usage(token_usage, repair.token_usage)
                generation_latency_ms += repair.total_latency_ms or 0
                citation_ids = _valid_citation_ids(answer, len(hits))
            if not citation_ids:
                raise AppError(
                    code="INVALID_LLM_CITATIONS",
                    message="LLM response did not contain valid evidence citations",
                    status_code=502,
                    retryable=True,
                )
        except AppError as error:
            error.trace_retrieval_hits = [_trace_hit(hit) for hit in hits]
            error.trace_retrieval_latency_ms = latency_ms
            error.trace_rewritten_query = retrieval_query if retrieval_query != query else None
            error.trace_prompt = {"attempts": prompt_attempts}
            error.trace_token_usage = token_usage
            error.trace_generation_latency_ms = generation_latency_ms or None
            error.trace_first_token_latency_ms = first_token_latency_ms
            raise

        return RagResult(
            answer=answer,
            citations=[_citation(index, hits[index - 1]) for index in citation_ids],
            abstained=False,
            retrieval_latency_ms=latency_ms,
            rewritten_query=retrieval_query if retrieval_query != query else None,
            prompt={"attempts": prompt_attempts},
            token_usage=token_usage,
            generation_latency_ms=generation_latency_ms or None,
            first_token_latency_ms=first_token_latency_ms,
            retrieval_hits=[_trace_hit(hit) for hit in hits],
        )

    async def _repair_citations(self, user_prompt: str) -> LLMGeneration:
        return generation_result(await self._llm_client.generate(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
        ))


def _citation_repair_prompt(answer: str, evidence: str, query: str) -> str:
    return (
        f"问题：\n{query}\n\n证据：\n{evidence}\n\n"
        f"待修复回答：\n{answer}\n\n"
        "请重新输出回答，为每个关键结论补充有效证据编号。不要解释修复过程。"
    )


def _merge_token_usage(left: dict[str, int], right: dict[str, int]) -> dict[str, int]:
    merged = dict(left)
    for key, value in right.items():
        merged[key] = merged.get(key, 0) + value
    return merged


def _build_evidence(hits: list[SearchHit]) -> str:
    blocks = []
    for index, hit in enumerate(hits, start=1):
        title = str(hit.payload.get("title", ""))
        heading = " > ".join(str(value) for value in hit.payload.get("heading_path", []))
        content = str(hit.payload.get("content", ""))
        blocks.append(f"[{index}] 文档：{title}\n章节：{heading}\n原文：{content}")
    return "\n\n".join(blocks)


def _select_context_hits(
    hits: list[SearchHit],
    *,
    max_chars: int,
    max_chunks: int,
) -> list[SearchHit]:
    selected: list[SearchHit] = []
    used_chars = 0
    for hit in hits:
        content_length = len(str(hit.payload.get("content", "")))
        if selected and used_chars + content_length > max_chars:
            continue
        selected.append(hit)
        used_chars += content_length
        if len(selected) >= max_chunks:
            break
    return selected


def _build_history(history: list[tuple[str, str]]) -> str:
    if not history:
        return "无"
    return "\n".join(f"{role}: {content}" for role, content in history)


def _rewrite_query(query: str, history: list[tuple[str, str]]) -> str:
    if not history:
        return query
    normalized = query.strip()
    needs_context = len(normalized) <= 24 or any(
        marker in normalized
        for marker in ("这个", "那个", "它", "该版本", "上面", "刚才", "呢？", "怎么办")
    )
    if not needs_context:
        return query
    previous_user_query = next(
        (content for role, content in reversed(history) if role == "user" and content.strip()),
        "",
    )
    if not previous_user_query:
        return query
    return f"{previous_user_query}\n追问：{normalized}"


def _valid_citation_ids(answer: str, maximum: int) -> list[int]:
    raw_ids = [int(value) for value in CITATION_PATTERN.findall(answer)]
    if any(value < 1 or value > maximum for value in raw_ids):
        return []
    return list(dict.fromkeys(raw_ids))


def _citation(citation_id: int, hit: SearchHit) -> Citation:
    return Citation(
        citation_id=citation_id,
        chunk_id=hit.chunk_id,
        document_id=hit.document_id,
        title=str(hit.payload.get("title", "")),
        heading_path=[str(value) for value in hit.payload.get("heading_path", [])],
        content=str(hit.payload.get("content", "")),
        retrieval_score=hit.retrieval_score,
        rerank_score=hit.rerank_score,
    )


def _trace_hit(hit: SearchHit) -> dict[str, object]:
    return {
        "chunk_id": str(hit.chunk_id),
        "document_id": str(hit.document_id),
        "retrieval_score": hit.retrieval_score,
        "rerank_score": hit.rerank_score,
        "title": str(hit.payload.get("title", "")),
        "heading_path": [str(value) for value in hit.payload.get("heading_path", [])],
        "content": str(hit.payload.get("content", "")),
        "retrieval_stages": hit.payload.get("retrieval_stages", {}),
    }
