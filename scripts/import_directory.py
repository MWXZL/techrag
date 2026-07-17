import argparse
import json
import mimetypes
from pathlib import Path

import httpx

SUPPORTED_SUFFIXES = {".md", ".markdown", ".pdf", ".html", ".htm", ".json", ".txt"}


def main() -> None:
    parser = argparse.ArgumentParser(description="Recursively import documents into TechRAG")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--knowledge-base-id", required=True)
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--token")
    parser.add_argument("--document-type", default="guide")
    parser.add_argument("--project")
    parser.add_argument("--version")
    parser.add_argument("--module")
    parser.add_argument(
        "--document-status",
        choices=("active", "deprecated", "draft"),
        default="active",
    )
    parser.add_argument("--visibility", choices=("public", "private", "group"), default="private")
    parser.add_argument("--allowed-group-id", action="append", default=[])
    parser.add_argument("--stop-on-error", action="store_true")
    args = parser.parse_args()

    directory = args.directory.resolve()
    if not directory.is_dir():
        parser.error(f"directory does not exist: {directory}")
    if args.visibility == "group" and not args.allowed_group_id:
        parser.error("group visibility requires at least one --allowed-group-id")

    paths = sorted(
        path
        for path in directory.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES
    )
    if not paths:
        parser.error("directory contains no supported documents")

    headers = {"Authorization": f"Bearer {args.token}"} if args.token else {}
    endpoint = (
        f"{args.api_url.rstrip('/')}/api/v1/knowledge-bases/{args.knowledge_base_id}/documents"
    )
    results: list[dict[str, object]] = []
    with httpx.Client(headers=headers, timeout=600) as client:
        for path in paths:
            relative = path.relative_to(directory).as_posix()
            try:
                with path.open("rb") as stream:
                    response = client.post(
                        endpoint,
                        files={
                            "file": (
                                path.name,
                                stream,
                                mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                            )
                        },
                        data={
                            "document_type": args.document_type,
                            "project": args.project or "",
                            "version": args.version or "",
                            "module": args.module or "",
                            "document_status": args.document_status,
                            "visibility": args.visibility,
                            "allowed_group_ids": json.dumps(args.allowed_group_id),
                        },
                    )
                response.raise_for_status()
                payload = response.json()
                results.append(
                    {
                        "path": relative,
                        "status": "duplicate" if payload["duplicate"] else "succeeded",
                        "document_id": payload["document_id"],
                        "chunk_count": payload["chunk_count"],
                    }
                )
            except (OSError, httpx.HTTPError, KeyError, ValueError) as error:
                results.append({"path": relative, "status": "failed", "error": str(error)})
                if args.stop_on_error:
                    break

    summary = {
        "directory": str(directory),
        "file_count": len(results),
        "succeeded": sum(item["status"] == "succeeded" for item in results),
        "duplicates": sum(item["status"] == "duplicate" for item in results),
        "failed": sum(item["status"] == "failed" for item in results),
        "results": results,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if summary["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
