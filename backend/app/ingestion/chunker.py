import re
from collections.abc import Iterable
from dataclasses import dataclass

from backend.app.ingestion.models import ChunkDraft, ParsedDocument, ParsedSection

TOKEN_PATTERN = re.compile(r"[\u3400-\u9fff]|[A-Za-z0-9_./:-]+|[^\s]")


@dataclass(frozen=True, slots=True)
class ApproximateTokenCounter:
    def count(self, text: str) -> int:
        return sum(1 for _ in TOKEN_PATTERN.finditer(text))

    def split(self, text: str, max_tokens: int) -> list[str]:
        matches = list(TOKEN_PATTERN.finditer(text))
        if len(matches) <= max_tokens:
            return [text.strip()] if text.strip() else []
        parts = []
        for start in range(0, len(matches), max_tokens):
            batch = matches[start : start + max_tokens]
            char_start = batch[0].start()
            char_end = batch[-1].end()
            parts.append(text[char_start:char_end].strip())
        return [part for part in parts if part]


class HeadingAwareChunker:
    def __init__(
        self,
        *,
        target_tokens: int = 550,
        max_tokens: int = 800,
        overlap_tokens: int = 100,
        counter: ApproximateTokenCounter | None = None,
    ) -> None:
        if not 0 <= overlap_tokens < target_tokens <= max_tokens:
            raise ValueError("expected 0 <= overlap < target <= max tokens")
        self.target_tokens = target_tokens
        self.max_tokens = max_tokens
        self.overlap_tokens = overlap_tokens
        self.counter = counter or ApproximateTokenCounter()

    def chunk(self, document: ParsedDocument) -> list[ChunkDraft]:
        drafts: list[ChunkDraft] = []
        for section in document.sections:
            for content in self._chunk_section(section):
                drafts.append(
                    ChunkDraft(
                        ordinal=len(drafts),
                        heading_path=section.heading_path,
                        content=content,
                        token_count=self.counter.count(content),
                        metadata=section.metadata,
                    )
                )
        return drafts

    def _chunk_section(self, section: ParsedSection) -> Iterable[str]:
        units = self._semantic_units(section.content)
        current: list[str] = []

        for unit in units:
            expanded = self.counter.split(unit, self.max_tokens)
            for part in expanded:
                proposed = "\n\n".join([*current, part])
                if current and self.counter.count(proposed) > self.target_tokens:
                    yield "\n\n".join(current)
                    current = self._overlap(current)
                    proposed = "\n\n".join([*current, part])
                    while current and self.counter.count(proposed) > self.max_tokens:
                        current.pop(0)
                        proposed = "\n\n".join([*current, part])
                current.append(part)

        if current:
            yield "\n\n".join(current)

    def _overlap(self, units: list[str]) -> list[str]:
        if self.overlap_tokens == 0:
            return []
        selected: list[str] = []
        count = 0
        for unit in reversed(units):
            unit_count = self.counter.count(unit)
            if selected and count + unit_count > self.overlap_tokens:
                break
            selected.append(unit)
            count += unit_count
            if count >= self.overlap_tokens:
                break
        return list(reversed(selected))

    @staticmethod
    def _semantic_units(text: str) -> list[str]:
        units: list[str] = []
        current: list[str] = []
        in_fence = False
        for line in text.splitlines():
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
            if not line.strip() and not in_fence:
                value = "\n".join(current).strip()
                if value:
                    units.append(value)
                current = []
            else:
                current.append(line)
        value = "\n".join(current).strip()
        if value:
            units.append(value)
        return units
