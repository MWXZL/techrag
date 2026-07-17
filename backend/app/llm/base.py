from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True, slots=True)
class LLMGeneration:
    content: str
    token_usage: dict[str, int] = field(default_factory=dict)
    first_token_latency_ms: float | None = None
    total_latency_ms: float | None = None


def generation_result(value: str | LLMGeneration) -> LLMGeneration:
    if isinstance(value, LLMGeneration):
        return value
    return LLMGeneration(content=value)


class LLMClient(Protocol):
    async def generate(
        self, *, system_prompt: str, user_prompt: str, json_mode: bool = False
    ) -> str | LLMGeneration: ...
