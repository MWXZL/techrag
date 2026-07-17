import argparse
import asyncio
import json
from time import perf_counter

import httpx


async def run_connection(
    client: httpx.AsyncClient,
    *,
    api_url: str,
    knowledge_base_id: str,
    index: int,
) -> dict[str, object]:
    started = perf_counter()
    events: list[str] = []
    async with client.stream(
        "POST",
        f"{api_url.rstrip('/')}/api/v1/chat/stream",
        json={
            "knowledge_base_id": knowledge_base_id,
            "query": f"并发连接验收：不存在的问题 {index}",
            "filters": {"status": "active"},
            "candidate_limit": 20,
            "top_k": 6,
        },
    ) as response:
        response.raise_for_status()
        async for line in response.aiter_lines():
            if line.startswith("event: "):
                events.append(line.removeprefix("event: "))
    return {
        "index": index,
        "events": events,
        "completed": "done" in events or "error" in events,
        "latency_ms": round((perf_counter() - started) * 1000, 2),
    }


async def async_main() -> None:
    parser = argparse.ArgumentParser(description="Verify concurrent TechRAG SSE connections")
    parser.add_argument("--knowledge-base-id", required=True)
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--token")
    parser.add_argument("--connections", type=int, default=10)
    args = parser.parse_args()
    headers = {"Authorization": f"Bearer {args.token}"} if args.token else {}
    async with httpx.AsyncClient(headers=headers, timeout=120) as client:
        results = await asyncio.gather(
            *(
                run_connection(
                    client,
                    api_url=args.api_url,
                    knowledge_base_id=args.knowledge_base_id,
                    index=index,
                )
                for index in range(args.connections)
            )
        )
    summary = {
        "connections": args.connections,
        "completed": sum(bool(result["completed"]) for result in results),
        "max_latency_ms": max(float(result["latency_ms"]) for result in results),
        "results": results,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if summary["completed"] != args.connections:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(async_main())
