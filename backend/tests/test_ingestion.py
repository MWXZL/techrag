import json

import fitz
import pytest

from backend.app.core.errors import AppError
from backend.app.ingestion.chunker import HeadingAwareChunker
from backend.app.ingestion.hashing import content_sha256
from backend.app.ingestion.models import ParsedDocument, ParsedSection
from backend.app.ingestion.parsers import ParserRegistry


def test_markdown_parser_preserves_heading_hierarchy_and_code() -> None:
    source = b"""# Worker Guide

Introduction.

## Environment

Set the token:

```bash
export TOKEN=value
```

### Timeout

Use 30 seconds.
"""
    document = ParserRegistry().parse(content=source, filename="worker.md")

    assert document.title == "Worker Guide"
    assert [section.heading_path for section in document.sections] == [
        ["Worker Guide"],
        ["Worker Guide", "Environment"],
        ["Worker Guide", "Environment", "Timeout"],
    ]
    assert "export TOKEN=value" in document.sections[1].content


def test_json_parser_creates_sections_for_top_level_keys() -> None:
    source = json.dumps(
        {"title": "API Reference", "timeouts": {"connect": 3, "request": 30}}
    ).encode()
    document = ParserRegistry().parse(content=source, filename="api.json")

    assert document.title == "API Reference"
    assert [section.heading_path for section in document.sections] == [
        ["title"],
        ["timeouts"],
    ]
    assert '"request": 30' in document.sections[1].content


def test_pdf_parser_preserves_page_numbers() -> None:
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Deployment requirements")
    content = pdf.tobytes()
    pdf.close()

    document = ParserRegistry().parse(content=content, filename="deploy.pdf")

    assert document.metadata["page_count"] == 1
    assert document.sections[0].metadata["page"] == 1
    assert "Deployment requirements" in document.sections[0].content


def test_parser_registry_rejects_unsupported_files() -> None:
    with pytest.raises(AppError) as captured:
        ParserRegistry().parse(content=b"data", filename="archive.zip")

    assert captured.value.code == "UNSUPPORTED_DOCUMENT_TYPE"
    assert captured.value.status_code == 415


def test_chunker_respects_heading_and_maximum_size() -> None:
    document = ParsedDocument(
        title="Guide",
        sections=[
            ParsedSection(
                heading_path=["Guide", "Retries"],
                content="\n\n".join(f"paragraph {index} " * 8 for index in range(8)),
                metadata={"page": 2},
            )
        ],
    )
    chunks = HeadingAwareChunker(
        target_tokens=30,
        max_tokens=40,
        overlap_tokens=8,
    ).chunk(document)

    assert len(chunks) > 1
    assert [chunk.ordinal for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.heading_path == ["Guide", "Retries"] for chunk in chunks)
    assert all(chunk.metadata == {"page": 2} for chunk in chunks)
    assert all(chunk.token_count <= 40 for chunk in chunks)


def test_chunker_keeps_fenced_code_block_together_when_it_fits() -> None:
    document = ParsedDocument(
        title="Guide",
        sections=[
            ParsedSection(
                content="Before\n\n```python\nprint('hello')\nprint('world')\n```\n\nAfter"
            )
        ],
    )
    chunks = HeadingAwareChunker(
        target_tokens=50,
        max_tokens=60,
        overlap_tokens=5,
    ).chunk(document)

    assert len(chunks) == 1
    assert "```python\nprint('hello')\nprint('world')\n```" in chunks[0].content


def test_content_hash_is_stable() -> None:
    assert content_sha256(b"same") == content_sha256(b"same")
    assert content_sha256(b"same") != content_sha256(b"different")
