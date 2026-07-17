import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a TechRAG JSONL evaluation dataset")
    parser.add_argument("--knowledge-base-id", required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--name", default="CLI evaluation")
    parser.add_argument(
        "--mode",
        choices=("dense", "hybrid", "hybrid_rerank", "hybrid_no_metadata_filter"),
        default="hybrid_rerank",
    )
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--token")
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()

    cases = [
        json.loads(line)
        for line in args.dataset.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    payload = json.dumps(
        {
            "name": args.name,
            "knowledge_base_id": args.knowledge_base_id,
            "mode": args.mode,
            "candidate_limit": 20,
            "top_k": 10,
            "cases": cases,
        }
    ).encode()
    headers = {"Content-Type": "application/json"}
    if args.token:
        headers["Authorization"] = f"Bearer {args.token}"
    request = Request(
        f"{args.api_url.rstrip('/')}/api/v1/evaluations/runs",
        data=payload,
        headers=headers,
        method="POST",
    )
    with urlopen(request, timeout=600) as response:  # noqa: S310 - URL is CLI-controlled
        result = json.load(response)
    if args.summary_only:
        result = {
            "id": result["id"],
            "name": result["name"],
            "mode": result["mode"],
            "status": result["status"],
            "case_count": result["case_count"],
            "completed_count": result["completed_count"],
            "metrics": result["metrics"],
        }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
