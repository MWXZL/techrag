from types import SimpleNamespace

import pytest

from backend.app.core.errors import AppError
from backend.app.llm.openai_compatible import OpenAICompatibleClient


class FakeStream:
    def __init__(self, chunks: list[object]) -> None:
        self._chunks = chunks

    def __aiter__(self):
        self._iterator = iter(self._chunks)
        return self

    async def __anext__(self):
        try:
            return next(self._iterator)
        except StopIteration as error:
            raise StopAsyncIteration from error


class FakeCompletions:
    async def create(self, **kwargs: object) -> FakeStream:
        assert kwargs["stream"] is True
        assert kwargs["stream_options"] == {"include_usage": True}
        return FakeStream(
            [
                SimpleNamespace(
                    choices=[SimpleNamespace(delta=SimpleNamespace(content="Answer "))],
                    usage=None,
                ),
                SimpleNamespace(
                    choices=[SimpleNamespace(delta=SimpleNamespace(content="[1]"))],
                    usage=None,
                ),
                SimpleNamespace(
                    choices=[],
                    usage=SimpleNamespace(
                        prompt_tokens=12,
                        completion_tokens=3,
                        total_tokens=15,
                    ),
                ),
            ]
        )


def client(api_key: str | None) -> OpenAICompatibleClient:
    value = OpenAICompatibleClient(
        api_key=api_key,
        base_url="https://example.test/v1",
        model="test-model",
        timeout_seconds=5,
        max_tokens=128,
    )
    if api_key:
        value._client = SimpleNamespace(  # type: ignore[assignment]
            chat=SimpleNamespace(completions=FakeCompletions())
        )
    return value


@pytest.mark.asyncio
async def test_streaming_generation_collects_content_usage_and_latency() -> None:
    result = await client("test-key").generate(system_prompt="system", user_prompt="user")

    assert result.content == "Answer [1]"
    assert result.token_usage == {
        "prompt_tokens": 12,
        "completion_tokens": 3,
        "total_tokens": 15,
    }
    assert result.first_token_latency_ms is not None
    assert result.first_token_latency_ms >= 0
    assert result.total_latency_ms is not None
    assert result.total_latency_ms >= result.first_token_latency_ms


@pytest.mark.asyncio
async def test_generation_rejects_missing_api_key_before_client_creation() -> None:
    with pytest.raises(AppError) as captured:
        await client(None).generate(system_prompt="system", user_prompt="user")

    assert captured.value.code == "LLM_NOT_CONFIGURED"
