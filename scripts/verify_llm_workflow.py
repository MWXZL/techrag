import argparse
import json

import httpx


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify generation, trace metadata, and memory")
    parser.add_argument("--knowledge-base-id", required=True)
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--token")
    parser.add_argument("--exchanges", type=int, default=7)
    parser.add_argument("--keep-session", action="store_true")
    args = parser.parse_args()
    if args.exchanges < 7:
        parser.error("at least 7 exchanges are required to trigger default compaction")

    headers = {"Authorization": f"Bearer {args.token}"} if args.token else {}
    base = f"{args.api_url.rstrip('/')}/api/v1"
    request_ids: list[str] = []
    with httpx.Client(headers=headers, timeout=180) as client:
        response = client.post(
            f"{base}/sessions",
            json={
                "knowledge_base_id": args.knowledge_base_id,
                "title": "LLM acceptance verification",
            },
        )
        response.raise_for_status()
        session_id = response.json()["id"]
        try:
            for _ in range(args.exchanges):
                response = client.post(
                    f"{base}/chat",
                    json={
                        "knowledge_base_id": args.knowledge_base_id,
                        "session_id": session_id,
                        "query": "What is the default timeout of API Gateway?",
                        "filters": {
                            "project": "orion",
                            "version": "2.1",
                            "module": "gateway",
                            "status": "active",
                        },
                    },
                )
                response.raise_for_status()
                result = response.json()
                assert result["citations"], "generated answer has no citations"
                request_ids.append(result["request_id"])

            trace_response = client.get(f"{base}/traces/{request_ids[-1]}")
            trace_response.raise_for_status()
            trace = trace_response.json()
            assert trace["prompt"], "trace prompt is empty"
            assert trace["token_usage"].get("total_tokens", 0) > 0, "token usage is empty"
            assert trace["first_token_latency_ms"] is not None, "first-token latency is empty"
            assert trace["generation_latency_ms"] is not None, "generation latency is empty"

            session_response = client.get(f"{base}/sessions/{session_id}")
            session_response.raise_for_status()
            session = session_response.json()
            assert session["summary"], "conversation summary was not generated"
            assert len(session["messages"]) <= 6, "compaction did not retain the configured window"
        finally:
            if not args.keep_session:
                client.delete(f"{base}/sessions/{session_id}").raise_for_status()

    print(
        json.dumps(
            {
                "status": "passed",
                "session_id": session_id,
                "exchange_count": args.exchanges,
                "remaining_messages": len(session["messages"]),
                "summary_length": len(session["summary"]),
                "last_request_id": request_ids[-1],
                "token_usage": trace["token_usage"],
                "first_token_latency_ms": trace["first_token_latency_ms"],
                "generation_latency_ms": trace["generation_latency_ms"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
