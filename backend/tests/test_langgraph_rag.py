from uuid import uuid4

import pytest

from backend.app.core.errors import AppError
from backend.app.rag.service import REFUSAL_ANSWER
from backend.app.vectorstore.models import Principal, RetrievalFilters, SearchHit
from backend.langchain_app.rag.graph import RagDeps
from backend.langchain_app.rag.service import LangGraphRagService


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


def _hit(content: str, title: str = "Worker Guide") -> SearchHit:
    return SearchHit(
        chunk_id=uuid4(),
        document_id=uuid4(),
        score=0.9,
        retrieval_score=0.7,
        rerank_score=0.9,
        payload={"title": title, "heading_path": ["Timeout"], "content": content},
    )


async def _answer(service: LangGraphRagService, query: str = "超时是多少？"):
    return await service.answer(
        knowledge_base_id=uuid4(),
        query=query,
        principal=Principal(user_id=uuid4()),
        filters=RetrievalFilters(),
    )


@pytest.mark.asyncio
async def test_langgraph_rag_returns_only_citations_used_by_the_model() -> None:
    service = LangGraphRagService(
        RagDeps(
            retrieval_service=RetrievalStub([_hit("first"), _hit("30 seconds")]),  # type: ignore[arg-type]
            llm_client=LlmStub(["Worker 超时应设置为 30 秒。[2]"]),
        )
    )

    result = await _answer(service)

    assert result.answer.endswith("[2]")
    assert [item.citation_id for item in result.citations] == [2]
    assert result.citations[0].content == "30 seconds"
    assert result.abstained is False


@pytest.mark.asyncio
async def test_langgraph_rag_abstains_when_no_hits() -> None:
    service = LangGraphRagService(
        RagDeps(
            retrieval_service=RetrievalStub([]),  # type: ignore[arg-type]
            llm_client=LlmStub([]),
        )
    )

    result = await _answer(service)

    assert result.abstained is True
    assert result.answer == REFUSAL_ANSWER
    assert result.citations == []


@pytest.mark.asyncio
async def test_langgraph_rag_repairs_citations_once() -> None:
    service = LangGraphRagService(
        RagDeps(
            retrieval_service=RetrievalStub([_hit("30 seconds")]),  # type: ignore[arg-type]
            llm_client=LlmStub(["没有引用编号的答案", "修复后答案 [1]"]),
        )
    )

    result = await _answer(service)

    assert result.answer.endswith("[1]")
    assert [item.citation_id for item in result.citations] == [1]
    assert [a["purpose"] for a in result.prompt["attempts"]] == [
        "answer",
        "citation_repair",
    ]


@pytest.mark.asyncio
async def test_langgraph_rag_fails_when_repair_still_invalid() -> None:
    service = LangGraphRagService(
        RagDeps(
            retrieval_service=RetrievalStub([_hit("30 seconds")]),  # type: ignore[arg-type]
            llm_client=LlmStub(["无引用", "依旧无引用"]),
        )
    )

    with pytest.raises(AppError) as exc:
        await _answer(service)

    assert exc.value.code == "INVALID_LLM_CITATIONS"


@pytest.mark.asyncio
async def test_langgraph_rag_propagates_llm_configuration_errors() -> None:
    class FailingLlmStub:
        async def generate(self, **_: str) -> str:
            raise AppError(code="LLM_NOT_CONFIGURED", message="missing", status_code=503)

    service = LangGraphRagService(
        RagDeps(
            retrieval_service=RetrievalStub([_hit("30 seconds")]),  # type: ignore[arg-type]
            llm_client=FailingLlmStub(),
        )
    )

    with pytest.raises(AppError) as exc:
        await _answer(service)

    assert exc.value.code == "LLM_NOT_CONFIGURED"
