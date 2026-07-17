import argparse
import json
import statistics
from pathlib import Path

from backend.app.ingestion.chunker import HeadingAwareChunker
from backend.app.ingestion.parsers import ParserRegistry

CONFIGURATIONS = {
    "compact": {"target_tokens": 300, "max_tokens": 450, "overlap_tokens": 60},
    "default": {"target_tokens": 550, "max_tokens": 800, "overlap_tokens": 100},
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare TechRAG chunking configurations")
    parser.add_argument("--corpus", type=Path, default=Path("data/corpus/orion"))
    args = parser.parse_args()
    paths = sorted(path for path in args.corpus.rglob("*") if path.is_file())
    if not paths:
        parser.error("corpus contains no files")

    registry = ParserRegistry()
    output: dict[str, object] = {"corpus": str(args.corpus), "document_count": len(paths)}
    signatures: dict[str, list[tuple[str, tuple[str, ...], str]]] = {}
    for name, parameters in CONFIGURATIONS.items():
        chunker = HeadingAwareChunker(**parameters)
        chunks = []
        signature = []
        for path in paths:
            parsed = registry.parse(content=path.read_bytes(), filename=path.name)
            document_chunks = chunker.chunk(parsed)
            chunks.extend(document_chunks)
            signature.extend(
                (path.name, tuple(chunk.heading_path), chunk.content)
                for chunk in document_chunks
            )
        token_counts = [chunk.token_count for chunk in chunks]
        signatures[name] = signature
        output[name] = {
            "parameters": parameters,
            "chunk_count": len(chunks),
            "mean_tokens": round(statistics.mean(token_counts), 2),
            "median_tokens": round(statistics.median(token_counts), 2),
            "max_tokens": max(token_counts),
        }
    output["identical_chunks"] = signatures["compact"] == signatures["default"]
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
