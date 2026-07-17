import argparse
import json
from pathlib import Path

import httpx


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the TechRAG smoke corpus and dataset")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path, default=Path("data/eval/smoke.jsonl"))
    parser.add_argument(
        "--no-write",
        action="store_true",
        help="return generated cases in JSON without updating the dataset file",
    )
    args = parser.parse_args()
    source = Path("data/corpus/worker-guide.md")

    with httpx.Client(base_url=args.api_url, timeout=180) as client:
        response = client.post(
            "/api/v1/knowledge-bases",
            json={
                "name": "TechRAG Smoke Verification",
                "description": "Reproducible one-document evaluation fixture",
            },
        )
        response.raise_for_status()
        knowledge_base_id = response.json()["id"]
        with source.open("rb") as stream:
            response = client.post(
                f"/api/v1/knowledge-bases/{knowledge_base_id}/documents",
                files={"file": (source.name, stream, "text/markdown")},
                data={
                    "document_type": "guide",
                    "project": "techrag",
                    "version": "2.1",
                    "module": "worker",
                    "visibility": "private",
                },
            )
        response.raise_for_status()
        document_id = response.json()["document_id"]
        detail = client.get(
            f"/api/v1/knowledge-bases/{knowledge_base_id}/documents/{document_id}"
        )
        detail.raise_for_status()

    chunks = {
        chunk["heading_path"][-1]: chunk["id"] for chunk in detail.json()["chunks"]
    }
    cases = build_cases(chunks)
    if not args.no_write:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            "\n".join(json.dumps(case, ensure_ascii=False) for case in cases) + "\n",
            encoding="utf-8",
        )
    print(
        json.dumps(
            {
                "knowledge_base_id": knowledge_base_id,
                "document_id": document_id,
                "chunk_count": len(chunks),
                "case_count": len(cases),
                "dataset": str(args.output),
                "cases": cases if args.no_write else None,
            },
            indent=2,
        )
    )


def build_cases(chunks: dict[str, str]) -> list[dict[str, object]]:
    filters = {"project": "techrag", "version": "2.1", "module": "worker"}
    return [
        case(
            "smoke_timeout",
            "How should a tool call timeout be investigated?",
            filters,
            [chunks["Tool call timeout"]],
            "Verify endpoint reachability and compare Agent, Worker, and connection timeouts.",
            "single_document_fact",
        ),
        case(
            "smoke_environment",
            "Which environment variables are required by Worker Service?",
            filters,
            [chunks["Required environment variables"]],
            "WORKER_TOKEN, DATABASE_URL, and TOOL_TIMEOUT_SECONDS.",
            "keyword",
        ),
        case(
            "smoke_version",
            "What changed in Worker version 2.1?",
            filters,
            [chunks["Version 2.1 changes"]],
            "Version 2.1 adds a request ID to every tool invocation.",
            "version_filter",
        ),
        case(
            "smoke_overview",
            "What does Worker Service do?",
            filters,
            [chunks["Worker Service Guide"]],
            "It executes asynchronous tool calls for the Agent runtime.",
            "single_document_fact",
        ),
        case(
            "smoke_no_answer",
            "What configuration was added in version 1.0?",
            {**filters, "version": "1.0"},
            [],
            None,
            "no_answer",
            should_abstain=True,
        ),
    ]


def case(
    case_id: str,
    question: str,
    filters: dict[str, str],
    relevant: list[str],
    reference_answer: str | None,
    category: str,
    *,
    should_abstain: bool = False,
) -> dict[str, object]:
    return {
        "id": case_id,
        "question": question,
        "filters": filters,
        "relevant_chunk_ids": relevant,
        "forbidden_chunk_ids": [],
        "reference_answer": reference_answer,
        "must_cite": not should_abstain,
        "should_abstain": should_abstain,
        "category": category,
    }


if __name__ == "__main__":
    main()
