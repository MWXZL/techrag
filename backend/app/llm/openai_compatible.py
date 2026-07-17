from time import perf_counter

from openai import APIError, APITimeoutError, AsyncOpenAI, RateLimitError

from backend.app.core.errors import AppError
from backend.app.llm.base import LLMGeneration


class OpenAICompatibleClient:
    def __init__(
        self,
        *,
        api_key: str | None,
        base_url: str,
        model: str,
        timeout_seconds: float,
        max_tokens: int,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._max_tokens = max_tokens
        self._client: AsyncOpenAI | None = None

    async def generate(
        self, *, system_prompt: str, user_prompt: str, json_mode: bool = False
    ) -> LLMGeneration:
        if not self._api_key:
            raise AppError(
                code="LLM_NOT_CONFIGURED",
                message="LLM API key is not configured",
                status_code=503,
            )
        started = perf_counter()
        try:
            request: dict[str, object] = {
                "model": self._model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0,
                "max_tokens": self._max_tokens,
                "stream": True,
                "stream_options": {"include_usage": True},
            }
            if json_mode:
                request["response_format"] = {"type": "json_object"}
            stream = await self._get_client().chat.completions.create(**request)
            content_parts: list[str] = []
            first_token_latency_ms: float | None = None
            token_usage: dict[str, int] = {}
            async for chunk in stream:
                if chunk.choices:
                    content = chunk.choices[0].delta.content
                    if content:
                        if first_token_latency_ms is None:
                            first_token_latency_ms = _elapsed_ms(started)
                        content_parts.append(content)
                if chunk.usage is not None:
                    token_usage = {
                        "prompt_tokens": chunk.usage.prompt_tokens,
                        "completion_tokens": chunk.usage.completion_tokens,
                        "total_tokens": chunk.usage.total_tokens,
                    }
        except RateLimitError as error:
            raise AppError(
                code="LLM_RATE_LIMITED",
                message="LLM provider rate limit exceeded",
                status_code=503,
                retryable=True,
            ) from error
        except APITimeoutError as error:
            raise AppError(
                code="LLM_TIMEOUT",
                message="LLM request timed out",
                status_code=504,
                retryable=True,
            ) from error
        except APIError as error:
            raise AppError(
                code="LLM_REQUEST_FAILED",
                message="LLM provider request failed",
                status_code=502,
                retryable=True,
            ) from error

        content = "".join(content_parts)
        if not content:
            raise AppError(
                code="LLM_EMPTY_RESPONSE",
                message="LLM provider returned an empty response",
                status_code=502,
                retryable=True,
            )
        return LLMGeneration(
            content=content.strip(),
            token_usage=token_usage,
            first_token_latency_ms=first_token_latency_ms,
            total_latency_ms=_elapsed_ms(started),
        )

    def _get_client(self) -> AsyncOpenAI:
        if self._client is None:
            self._client = AsyncOpenAI(
                api_key=self._api_key,
                base_url=self._base_url,
                timeout=self._timeout_seconds,
                max_retries=2,
            )
        return self._client


def _elapsed_ms(started: float) -> float:
    return round((perf_counter() - started) * 1000, 2)
