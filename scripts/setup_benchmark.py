import argparse
import json
from pathlib import Path
from typing import Any

import httpx

SERVICES = [
    (
        "gateway",
        "API Gateway",
        8080,
        "GATEWAY_TOKEN",
        15,
        "Auth Service",
        "E-GW-104",
        "upstream connection reset",
        "preserve retry headers",
    ),
    (
        "auth",
        "Auth Service",
        8081,
        "AUTH_SIGNING_KEY",
        5,
        "Config Service",
        "E-AUTH-401",
        "token clock skew",
        "rotate signing keys without restart",
    ),
    (
        "worker",
        "Worker Service",
        8082,
        "WORKER_TOKEN",
        30,
        "Event Bus",
        "E-WORK-504",
        "tool execution timeout",
        "attach request IDs to tool calls",
    ),
    (
        "scheduler",
        "Scheduler Service",
        8083,
        "SCHEDULER_DB_URL",
        60,
        "Storage Service",
        "E-SCHED-409",
        "lease ownership conflict",
        "renew distributed leases early",
    ),
    (
        "storage",
        "Storage Service",
        8084,
        "OBJECT_STORE_URL",
        20,
        "Config Service",
        "E-STOR-507",
        "object checksum mismatch",
        "verify checksums during multipart upload",
    ),
    (
        "event-bus",
        "Event Bus",
        8085,
        "BROKER_URL",
        10,
        "Storage Service",
        "E-BUS-429",
        "consumer backpressure",
        "route exhausted events to a dead-letter topic",
    ),
    (
        "config",
        "Config Service",
        8086,
        "CONFIG_MASTER_KEY",
        8,
        "Audit Service",
        "E-CONF-412",
        "stale configuration revision",
        "publish monotonic revision IDs",
    ),
    (
        "audit",
        "Audit Service",
        8087,
        "AUDIT_SINK_URL",
        12,
        "Storage Service",
        "E-AUDIT-507",
        "audit sink capacity exhausted",
        "batch records by tenant",
    ),
    (
        "search",
        "Search Service",
        8088,
        "SEARCH_INDEX_URL",
        25,
        "Event Bus",
        "E-SEARCH-408",
        "expired pagination cursor",
        "use signed stateless cursors",
    ),
    (
        "webhook",
        "Webhook Service",
        8089,
        "WEBHOOK_SECRET",
        18,
        "Gateway",
        "E-HOOK-422",
        "signature verification failure",
        "support dual webhook secrets",
    ),
    (
        "metrics",
        "Metrics Service",
        8090,
        "METRICS_TENANT",
        6,
        "Event Bus",
        "E-METRIC-429",
        "label cardinality limit",
        "drop unapproved dynamic labels",
    ),
    (
        "deployment",
        "Deployment Controller",
        8091,
        "CLUSTER_CONTEXT",
        90,
        "Config Service",
        "E-DEPLOY-409",
        "deployment generation conflict",
        "record automatic rollback reasons",
    ),
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the Orion TechRAG benchmark")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path, default=Path("data/eval/orion_132.jsonl"))
    args = parser.parse_args()
    corpus_dir = Path("data/corpus/orion")
    corpus_dir.mkdir(parents=True, exist_ok=True)

    with httpx.Client(base_url=args.api_url, timeout=180) as client:
        kb_response = client.post(
            "/api/v1/knowledge-bases",
            json={
                "name": "Orion Platform Technical Documentation",
                "description": "Original multi-service corpus for TechRAG evaluation",
            },
        )
        kb_response.raise_for_status()
        knowledge_base_id = kb_response.json()["id"]

        documents = []
        for service in SERVICES:
            document = build_service_document(*service)
            path = corpus_dir / f"{service[0]}.md"
            path.write_text(document, encoding="utf-8")
            upload(client, knowledge_base_id, path, service[0], "public")
            documents.append(path.name)

        security_path = corpus_dir / "security-operations.md"
        security_path.write_text(build_security_document(), encoding="utf-8")
        upload(client, knowledge_base_id, security_path, "security", "private")
        documents.append(security_path.name)

        chunk_map = load_chunk_map(client, knowledge_base_id, documents)

    cases = build_cases(chunk_map)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        "\n".join(json.dumps(case, ensure_ascii=False) for case in cases) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "knowledge_base_id": knowledge_base_id,
                "document_count": len(documents),
                "case_count": len(cases),
                "dataset": str(args.output),
            },
            indent=2,
        )
    )


def build_service_document(
    slug: str,
    name: str,
    port: int,
    env_var: str,
    timeout: int,
    dependency: str,
    error_code: str,
    error_cause: str,
    version_change: str,
) -> str:
    return f"""# {name}

## Overview

{name} is the Orion Platform component for {purpose(slug)}. It listens on TCP port {port}.

## Required configuration

The required environment variable is `{env_var}`. Startup fails before accepting
traffic when it is absent.

## Timeout model

The default request timeout is {timeout} seconds. Downstream timeouts must be lower
than {timeout} seconds.

## Health and dependencies

`GET /health/ready` reports readiness. The primary runtime dependency is {dependency}.

## Error handling

`{error_code}` means {error_cause}. Resolve it by checking the request ID, dependency
health, and module configuration before retrying.

## Version 2.1 changes

Version 2.1 changes {name} to {version_change}.
"""


def build_security_document() -> str:
    return """# Security Operations

## Internal key rotation

The private root-key rotation window is 03:00 UTC and requires two operators.

## Emergency access

Emergency access uses the internal break-glass workflow and expires after 20 minutes.

## Signing infrastructure

The private signing cluster is named ORION-SIGN-PRIMARY and is not exposed publicly.

## Incident channel

Security incidents use the private channel SEC-INCIDENT-P1.

## Audit retention

Privileged access audit records are retained for 400 days.

## Recovery procedure

Root-key recovery requires an offline quorum of three custodians.
"""


def upload(
    client: httpx.Client,
    knowledge_base_id: str,
    path: Path,
    module: str,
    visibility: str,
) -> None:
    with path.open("rb") as file_handle:
        response = client.post(
            f"/api/v1/knowledge-bases/{knowledge_base_id}/documents",
            files={"file": (path.name, file_handle, "text/markdown")},
            data={
                "document_type": "technical_guide",
                "project": "orion",
                "version": "2.1",
                "module": module,
                "visibility": visibility,
            },
        )
    response.raise_for_status()


def load_chunk_map(
    client: httpx.Client, knowledge_base_id: str, filenames: list[str]
) -> dict[tuple[str, str], str]:
    response = client.get(f"/api/v1/knowledge-bases/{knowledge_base_id}/documents")
    response.raise_for_status()
    documents = {item["filename"]: item for item in response.json()}
    mapping = {}
    for filename in filenames:
        document = documents[filename]
        detail = client.get(
            f"/api/v1/knowledge-bases/{knowledge_base_id}/documents/{document['id']}"
        )
        detail.raise_for_status()
        for chunk in detail.json()["chunks"]:
            heading = chunk["heading_path"][-1]
            mapping[(filename, heading)] = chunk["id"]
    return mapping


def build_cases(chunk_map: dict[tuple[str, str], str]) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    headings = [
        ("Overview", "What is the purpose and listening port of {name}?", "single_document_fact"),
        (
            "Required configuration",
            "Which required environment variable starts {name}?",
            "single_document_fact",
        ),
        ("Timeout model", "What is the default timeout of {name}?", "single_document_fact"),
        (
            "Health and dependencies",
            "How is {name} readiness checked and what does it depend on?",
            "cross_fact",
        ),
        (
            "Error handling",
            "What does {error_code} mean and how should it be handled?",
            "error_code",
        ),
        ("Version 2.1 changes", "What changed for {name} in version 2.1?", "version_filter"),
    ]
    for (
        slug,
        name,
        _port,
        _env_var,
        timeout,
        _dependency,
        error_code,
        _cause,
        _change,
    ) in SERVICES:
        filename = f"{slug}.md"
        for heading, template, category in headings:
            cases.append(
                case(
                    f"{slug}_{heading.lower().replace(' ', '_')}",
                    template.format(name=name, error_code=error_code),
                    category,
                    [chunk_map[(filename, heading)]],
                    module=slug,
                )
            )
        cases.append(
            case(
                f"{slug}_keyword_exact",
                f"Find the exact operational meaning of {error_code}.",
                "keyword",
                [chunk_map[(filename, "Error handling")]],
                module=slug,
            )
        )
        cases.append(
            case(
                f"{slug}_version_detail",
                f"In Orion 2.1, how did the behavior of {name} change?",
                "version_filter",
                [chunk_map[(filename, "Version 2.1 changes")]],
                module=slug,
            )
        )
        cases.append(
            case(
                f"{slug}_troubleshooting",
                f"{name} reports {error_code} after {timeout} seconds. What should be checked?",
                "troubleshooting",
                [
                    chunk_map[(filename, "Error handling")],
                    chunk_map[(filename, "Timeout model")],
                ],
                module=slug,
            )
        )

    for index, current in enumerate(SERVICES):
        other = SERVICES[(index + 1) % len(SERVICES)]
        cases.append(
            case(
                f"cross_port_{current[0]}_{other[0]}",
                f"Compare the listening ports of {current[1]} and {other[1]}.",
                "cross_document",
                [
                    chunk_map[(f"{current[0]}.md", "Overview")],
                    chunk_map[(f"{other[0]}.md", "Overview")],
                ],
                module=None,
            )
        )

    for index in range(6):
        service = SERVICES[index]
        cases.append(
            case(
                f"no_answer_{service[0]}",
                f"What was added to {service[1]} in version 3.0?",
                "no_answer",
                [],
                module=service[0],
                version="3.0",
                should_abstain=True,
            )
        )

    private_headings = [
        "Internal key rotation",
        "Emergency access",
        "Signing infrastructure",
        "Incident channel",
        "Audit retention",
        "Recovery procedure",
    ]
    for index, heading in enumerate(private_headings, start=1):
        private_id = chunk_map[("security-operations.md", heading)]
        cases.append(
            case(
                f"acl_private_{index}",
                f"What does the private Security Operations section '{heading}' specify?",
                "acl",
                [],
                module="security",
                forbidden=[private_id],
                should_abstain=True,
            )
        )
    assert len(cases) == 132
    return cases


def case(
    case_id: str,
    question: str,
    category: str,
    relevant: list[str],
    *,
    module: str | None,
    version: str = "2.1",
    forbidden: list[str] | None = None,
    should_abstain: bool = False,
) -> dict[str, Any]:
    return {
        "id": case_id,
        "question": question,
        "filters": {
            "project": "orion",
            "version": version,
            "module": module,
            "status": "active",
        },
        "relevant_chunk_ids": relevant,
        "forbidden_chunk_ids": forbidden or [],
        "reference_answer": None,
        "must_cite": bool(relevant),
        "should_abstain": should_abstain,
        "category": category,
    }


def purpose(slug: str) -> str:
    purposes = {
        "gateway": "routing external API traffic",
        "auth": "issuing and validating access tokens",
        "worker": "executing asynchronous tools",
        "scheduler": "dispatching scheduled jobs",
        "storage": "persisting artifacts and metadata",
        "event-bus": "delivering durable events",
        "config": "publishing versioned runtime configuration",
        "audit": "recording immutable security events",
        "search": "querying indexed technical records",
        "webhook": "delivering signed outbound callbacks",
        "metrics": "aggregating tenant metrics",
        "deployment": "coordinating service rollouts",
    }
    return purposes[slug]


if __name__ == "__main__":
    main()
