import argparse
import json
from pathlib import Path
from uuid import uuid4

import httpx


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify document lifecycle against a live API")
    parser.add_argument("--knowledge-base-id", required=True)
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--token")
    parser.add_argument("--file", type=Path, default=Path("data/corpus/worker-guide.md"))
    args = parser.parse_args()

    headers = {"Authorization": f"Bearer {args.token}"} if args.token else {}
    base = f"{args.api_url.rstrip('/')}/api/v1"
    kb_documents = f"{base}/knowledge-bases/{args.knowledge_base_id}/documents"
    filename = f"lifecycle-{uuid4().hex}.md"
    with httpx.Client(headers=headers, timeout=600) as client:
        with args.file.open("rb") as stream:
            upload = client.post(
                kb_documents,
                files={"file": (filename, stream, "text/markdown")},
                data={
                    "document_type": "lifecycle_smoke",
                    "project": "verification",
                    "version": "1.0",
                    "module": "lifecycle",
                    "visibility": "private",
                },
            )
        upload.raise_for_status()
        created = upload.json()
        document_id = created["document_id"]
        try:
            job = client.get(f"{base}/ingestion-jobs/{document_id}")
            job.raise_for_status()
            assert job.json()["status"] == "succeeded"
            assert job.json()["chunk_count"] == created["chunk_count"]

            reindex = client.post(f"{kb_documents}/{document_id}/reindex")
            reindex.raise_for_status()
            assert reindex.json()["chunk_count"] == created["chunk_count"]
        finally:
            deletion = client.delete(f"{kb_documents}/{document_id}")
            deletion.raise_for_status()

        missing = client.get(f"{base}/ingestion-jobs/{document_id}")
        assert missing.status_code == 404

    print(
        json.dumps(
            {
                "status": "passed",
                "document_id": document_id,
                "chunk_count": created["chunk_count"],
                "verified": ["upload", "job", "reindex", "delete"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
