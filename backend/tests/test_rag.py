from uuid import uuid4

import pytest

from backend.app.core.errors import AppError
from backend.app.llm.base import LLMGeneration
from backend.app.rag.service import (
    REFUSAL_ANSWER,
    RagService,
    _rewrite_query,
    _select_context_hits,
)
from backend.app.vectorstore.models import Principal, RetrievalFilters, SearchHit


class RetrievalStub:
    def __init__(self, hits: list[SearchHit]) -> None:
        self.hits = hits

    async def search(self, **_: object) -> tuple[list[SearchHit], float]:
        return self.hits, 12.5


class LlmStub:
    def __init__(self, responses: list[str]) -> None:
        self.responses = responses
        self.calls = 0

    async def generate(self, **_: str) -> str:
        response = self.responses[self.calls]
        self.calls += 1
        return response


class FailingLlmStub:
    async def generate(self, **_: str) -> str:
        raise AppError(code="LLM_NOT_CONFIGURED", message="missing", status_code=503)


def _hit(content: str, title: str = "Worker Guide") -> SearchHit:
    return SearchHit(
        chunk_id=uuid4(),
        document_id=uuid4(),
        score=0.9,
        retrieval_score=0.7,
        rerank_score=0.9,
        payload={
            "title": title,
            "heading_path": ["Timeout"],
            "content": content,
        },
    )


def test_query_rewrite_only_expands_context_dependent_followups() -> None:
    history = [("user", "v2.4 的 Gateway 超时如何配置？"), ("assistant", "answer")]

    assert _rewrite_query("那重试次数呢？", history) == (
        "v2.4 的 Gateway 超时如何配置？\n追问：那重试次数呢？"
    )
    standalone = "请比较 v2.4 与 v2.5 的 Gateway 认证配置差异"
    assert _rewrite_query(standalone, history) == standalone


def test_context_selection_enforces_chunk_and_character_budgets() -> None:
    hits = [_hit("a" * 10), _hit("b" * 10), _hit("c" * 10)]

    assert _select_context_hits(hits, max_chars=20, max_chunks=8) == hits[:2]
    assert _select_context_hits(hits, max_chars=100, max_chunks=1) == hits[:1]


@pytest.mark.asyncio
async def test_rag_answer_returns_only_citations_used_by_the_model() -> None:
    llm = LlmStub(["Worker 超时应设置为 30 秒。[2]"])
    service = RagService(
        retrieval_service=RetrievalStub([_hit("first"), _hit("30 seconds")]),  # type: ignore[arg-type]
        llm_client=llm,
    )

    result = await service.answer(
        knowledge_base_id=uuid4(),
        query="超时是多少？",
        principal=Principal(user_id=uuid4()),
        filters=RetrievalFilters(),
    )

    assert result.answer.endswith("[2]")
    assert [item.citation_id for item in result.citations] == [2]
    assert result.citations[0].content == "30 seconds"
    assert result.abstained is False


@pytest.mark.asyncio
async def test_rag_repairs_missing_citations_once() -> None:
    llm = LlmStub(["Timeout is 30 seconds.", "Timeout is 30 seconds.[1]"])
    service = RagService(
        retrieval_service=RetrievalStub([_hit("30 seconds")]),  # type: ignore[arg-type]
        llm_client=llm,
    )

    result = await service.answer(
        knowledge_base_id=uuid4(),
        query="timeout?",
        principal=Principal(user_id=uuid4()),
        filters=RetrievalFilters(),
    )

    assert result.answer == "Timeout is 30 seconds.[1]"
    assert llm.calls == 2


@pytest.mark.asyncio
async def test_rag_collects_generation_metadata_across_citation_repair() -> None:
    llm = LlmStub(
        [
            LLMGeneration(
                content="Timeout is 30 seconds.",
                token_usage={"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14},
                first_token_latency_ms=25.5,
                total_latency_ms=50.0,
            ),
            LLMGeneration(
                content="Timeout is 30 seconds.[1]",
                token_usage={"prompt_tokens": 12, "completion_tokens": 6, "total_tokens": 18},
                first_token_latency_ms=30.0,
                total_latency_ms=60.0,
            ),
        ]
    )
    service = RagService(
        retrieval_service=RetrievalStub([_hit("30 seconds")]),  # type: ignore[arg-type]
        llm_client=llm,
    )

    result = await service.answer(
        knowledge_base_id=uuid4(),
        query="timeout?",
        principal=Principal(user_id=uuid4()),
        filters=RetrievalFilters(),
    )

    assert result.token_usage == {
        "prompt_tokens": 22,
        "completion_tokens": 10,
        "total_tokens": 32,
    }
    assert result.first_token_latency_ms == 25.5
    assert result.generation_latency_ms == 110.0
    assert [attempt["purpose"] for attempt in result.prompt["attempts"]] == [
        "answer",
        "citation_repair",
    ]


@pytest.mark.asyncio
async def test_rag_abstains_without_calling_llm_when_retrieval_is_empty() -> None:
    llm = LlmStub([])
    service = RagService(
        retrieval_service=RetrievalStub([]),  # type: ignore[arg-type]
        llm_client=llm,
    )

    result = await service.answer(
        knowledge_base_id=uuid4(),
        query="unknown",
        principal=Principal(user_id=uuid4()),
        filters=RetrievalFilters(),
    )

    assert result.answer == REFUSAL_ANSWER
    assert result.abstained is True
    assert result.citations == []
    assert llm.calls == 0


@pytest.mark.asyncio
async def test_rag_attaches_retrieval_debug_data_to_llm_errors() -> None:
    hit = _hit("30 seconds")
    service = RagService(
        retrieval_service=RetrievalStub([hit]),  # type: ignore[arg-type]
        llm_client=FailingLlmStub(),
    )

    with pytest.raises(AppError) as captured:
        await service.answer(
            knowledge_base_id=uuid4(),
            query="timeout?",
            principal=Principal(user_id=uuid4()),
            filters=RetrievalFilters(),
        )

    assert captured.value.trace_retrieval_latency_ms == 12.5
    assert captured.value.trace_retrieval_hits[0]["chunk_id"] == str(hit.chunk_id)
