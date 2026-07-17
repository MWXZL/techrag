import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import fitz
from bs4 import BeautifulSoup, Tag
from markdown_it import MarkdownIt

from backend.app.core.errors import AppError
from backend.app.ingestion.models import ParsedDocument, ParsedSection


class DocumentParser(ABC):
    @abstractmethod
    def parse(self, *, content: bytes, filename: str) -> ParsedDocument:
        raise NotImplementedError


class TextParser(DocumentParser):
    def parse(self, *, content: bytes, filename: str) -> ParsedDocument:
        text = _decode_text(content).strip()
        return ParsedDocument(
            title=Path(filename).stem,
            sections=[ParsedSection(content=text)] if text else [],
        )


class MarkdownParser(DocumentParser):
    def __init__(self) -> None:
        self._markdown = MarkdownIt("commonmark")

    def parse(self, *, content: bytes, filename: str) -> ParsedDocument:
        text = _decode_text(content)
        lines = text.splitlines()
        tokens = self._markdown.parse(text)
        headings: list[tuple[int, int, str]] = []
        title = Path(filename).stem

        for index, token in enumerate(tokens):
            if token.type != "heading_open" or token.map is None:
                continue
            level = int(token.tag[1])
            inline = tokens[index + 1] if index + 1 < len(tokens) else None
            heading = inline.content.strip() if inline and inline.type == "inline" else ""
            headings.append((token.map[0], level, heading))
            if level == 1 and heading and title == Path(filename).stem:
                title = heading

        if not headings:
            stripped = text.strip()
            return ParsedDocument(
                title=title,
                sections=[ParsedSection(content=stripped)] if stripped else [],
            )

        sections: list[ParsedSection] = []
        preamble = "\n".join(lines[: headings[0][0]]).strip()
        if preamble:
            sections.append(ParsedSection(content=preamble))

        heading_path: list[str] = []
        for index, (start_line, level, heading) in enumerate(headings):
            heading_path = heading_path[: level - 1]
            heading_path.append(heading)
            content_start = start_line + 1
            content_end = headings[index + 1][0] if index + 1 < len(headings) else len(lines)
            section_text = "\n".join(lines[content_start:content_end]).strip()
            if section_text:
                sections.append(
                    ParsedSection(heading_path=list(heading_path), content=section_text)
                )

        return ParsedDocument(title=title, sections=sections)


class HtmlParser(DocumentParser):
    _BLOCK_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "pre", "li", "table"}

    def parse(self, *, content: bytes, filename: str) -> ParsedDocument:
        soup = BeautifulSoup(content, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()

        title = soup.title.get_text(" ", strip=True) if soup.title else Path(filename).stem
        heading_path: list[str] = []
        sections: list[ParsedSection] = []
        pending: list[str] = []

        def flush() -> None:
            section_text = "\n\n".join(item for item in pending if item).strip()
            if section_text:
                sections.append(
                    ParsedSection(heading_path=list(heading_path), content=section_text)
                )
            pending.clear()

        root = soup.body or soup
        for element in root.find_all(self._BLOCK_TAGS):
            if not isinstance(element, Tag):
                continue
            if element.name and element.name.startswith("h"):
                flush()
                level = int(element.name[1])
                heading = element.get_text(" ", strip=True)
                heading_path = heading_path[: level - 1]
                heading_path.append(heading)
                if level == 1 and heading:
                    title = heading
                continue
            if element.find_parent(self._BLOCK_TAGS - {"html", "body"}) is not None:
                continue
            value = element.get_text("\n" if element.name in {"pre", "table"} else " ", strip=True)
            if value:
                pending.append(value)
        flush()
        return ParsedDocument(title=title, sections=sections)


class JsonParser(DocumentParser):
    def parse(self, *, content: bytes, filename: str) -> ParsedDocument:
        try:
            value = json.loads(_decode_text(content))
        except json.JSONDecodeError as error:
            raise AppError(
                code="INVALID_JSON",
                message=f"invalid JSON at line {error.lineno}, column {error.colno}",
                status_code=422,
            ) from error

        title = Path(filename).stem
        sections: list[ParsedSection] = []
        if isinstance(value, dict):
            possible_title = value.get("title") or value.get("name")
            if isinstance(possible_title, str):
                title = possible_title
            for key, item in value.items():
                sections.append(
                    ParsedSection(
                        heading_path=[str(key)],
                        content=_json_text(item),
                        metadata={"json_key": str(key)},
                    )
                )
        elif isinstance(value, list):
            for index, item in enumerate(value):
                sections.append(
                    ParsedSection(
                        heading_path=[f"Item {index + 1}"],
                        content=_json_text(item),
                        metadata={"json_index": index},
                    )
                )
        else:
            sections.append(ParsedSection(content=_json_text(value)))
        return ParsedDocument(title=title, sections=sections)


class PdfParser(DocumentParser):
    def parse(self, *, content: bytes, filename: str) -> ParsedDocument:
        try:
            document = fitz.open(stream=content, filetype="pdf")
        except Exception as error:
            raise AppError(
                code="INVALID_PDF",
                message="the uploaded PDF cannot be parsed",
                status_code=422,
            ) from error

        metadata: dict[str, Any] = dict(document.metadata or {})
        title = str(metadata.get("title") or Path(filename).stem)
        sections = []
        for page_number, page in enumerate(document, start=1):
            page_text = page.get_text("text").strip()
            if page_text:
                sections.append(
                    ParsedSection(
                        heading_path=[f"Page {page_number}"],
                        content=page_text,
                        metadata={"page": page_number},
                    )
                )
        page_count = document.page_count
        document.close()
        return ParsedDocument(
            title=title,
            sections=sections,
            metadata={"page_count": page_count},
        )


class ParserRegistry:
    def __init__(self) -> None:
        markdown = MarkdownParser()
        text = TextParser()
        self._parsers: dict[str, DocumentParser] = {
            ".md": markdown,
            ".markdown": markdown,
            ".txt": text,
            ".log": text,
            ".html": HtmlParser(),
            ".htm": HtmlParser(),
            ".json": JsonParser(),
            ".pdf": PdfParser(),
        }

    @property
    def supported_extensions(self) -> set[str]:
        return set(self._parsers)

    def parse(self, *, content: bytes, filename: str) -> ParsedDocument:
        extension = Path(filename).suffix.lower()
        parser = self._parsers.get(extension)
        if parser is None:
            raise AppError(
                code="UNSUPPORTED_DOCUMENT_TYPE",
                message=f"unsupported document extension: {extension or '<none>'}",
                status_code=415,
                details={"supported_extensions": sorted(self.supported_extensions)},
            )
        return parser.parse(content=content, filename=filename)


def _decode_text(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise AppError(
            code="INVALID_TEXT_ENCODING",
            message="text documents must use UTF-8 encoding",
            status_code=422,
        ) from error


def _json_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)
