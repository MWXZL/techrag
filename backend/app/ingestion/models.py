from typing import Any

from pydantic import BaseModel, Field


class ParsedSection(BaseModel):
    heading_path: list[str] = Field(default_factory=list)
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class ParsedDocument(BaseModel):
    title: str
    sections: list[ParsedSection]
    metadata: dict[str, Any] = Field(default_factory=dict)


class ChunkDraft(BaseModel):
    ordinal: int
    heading_path: list[str]
    content: str
    token_count: int
    metadata: dict[str, Any] = Field(default_factory=dict)
