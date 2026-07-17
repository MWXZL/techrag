# Architecture

## System overview

```mermaid
flowchart LR
    Browser[React Console] -->|same-origin HTTP/SSE| Nginx[Nginx]
    Client[API Client] --> API
    Nginx --> API[FastAPI API]

    API --> Auth[JWT Principal + ACL]
    API --> Ingest[Ingestion Pipeline]
    API --> Retrieval[Retrieval Service]
    API --> RAG[RAG Service]
    API --> Agent[Bounded Agent]
    API --> Memory[Session Memory]
    API --> Trace[Trace / Replay / Eval]

    Ingest --> Parser[MD / PDF / HTML / JSON / TXT]
    Parser --> Chunker[Heading-aware Chunker]
    Chunker --> Embed[Dense + Sparse Embedder]
    Retrieval --> Embed
    Retrieval --> Rerank[Cross-Encoder Reranker]
    RAG --> LLM[OpenAI-compatible LLM]
    Agent --> Tools[4-tool Registry]
    Tools --> Retrieval
    Tools --> LLM

    Ingest --> PG[(PostgreSQL)]
    Memory --> PG
    Trace --> PG
    Ingest --> QD[(Qdrant)]
    Retrieval --> QD
```

The API layer depends on service interfaces and does not call model SDKs or Qdrant
directly. Dense embedding, sparse embedding, reranking, and generation are replaceable
adapters. A request UUID connects the HTTP response, structured logs, trace record,
tool calls, session messages, and Replay.

## Ingestion flow

```mermaid
sequenceDiagram
    participant U as Client
    participant A as FastAPI
    participant P as Parser/Chunker
    participant E as Embedder
    participant D as PostgreSQL
    participant Q as Qdrant

    U->>A: upload(file, metadata, visibility)
    A->>P: validate, parse, chunk
    A->>D: SHA-256 duplicate/update check
    A->>E: dense + sparse vectors
    A->>D: replace document chunks
    A->>Q: delete old document points
    A->>Q: upsert new points
    A->>D: status, duration, error
    A-->>U: document_id, chunk_count, duplicate
```

Embedding completes before stored chunks and vectors are replaced. A same-owner file
with the same knowledge base and filename is treated as an update. Reindex regenerates
vectors from auditable PostgreSQL chunks. Delete removes Qdrant points before deleting
the relational record so stale vectors cannot remain searchable.

## Retrieval and generation

```mermaid
flowchart TD
    Q[Original query] --> RW{Context-dependent follow-up?}
    RW -->|yes| RQ[Contextual rewritten query]
    RW -->|no| RQ2[Original query]
    RQ --> ACL[ACL + Metadata Filter]
    RQ2 --> ACL
    ACL --> D[Dense Top 20]
    ACL --> S[Sparse Top 20]
    D --> RRF[RRF Fusion]
    S --> RRF
    RRF --> RR[Optional Rerank]
    RR --> DD[Deduplicate + threshold]
    DD --> ADJ[Adjacent chunk expansion]
    ADJ --> B[Chunk and character budget]
    B --> G[Grounded generation]
    G --> C[Citation validation]
    C -->|invalid| Repair[One repair attempt]
    C -->|valid| Out[Answer + citations]
    Repair --> Out
```

ACL is part of both Qdrant prefetch filters. Unauthorized candidates never enter
Dense, Sparse, RRF, Rerank, Trace, or citations. Replay uses the current principal and
therefore re-evaluates permissions instead of reusing an old authorization snapshot.

## Agent state machine

The troubleshooting Agent executes a fixed, bounded state machine with at most five
tool calls. The registry validates every argument with Pydantic and applies tool
timeouts. `search_knowledge`, `get_document_section`, `compare_versions`, and
`build_troubleshooting_plan` persist success, empty result, validation failure, timeout,
and business error outcomes as tool-call records.

## Storage ownership

| Store | Authoritative data |
|---|---|
| PostgreSQL | Users, groups, permissions, documents, chunks, sessions, messages, traces, tool calls, evaluation runs/results |
| Qdrant | Dense/sparse vectors and retrieval payload required for pre-retrieval ACL and Metadata Filter |
| Docker volumes | PostgreSQL/Qdrant data and downloaded embedding/reranker model caches |

## Deployment

Docker Compose starts four services: `postgres`, `qdrant`, `api`, and `frontend`.
Nginx serves the React production bundle and proxies API/SSE requests to FastAPI on the
same origin. PostgreSQL health gates API startup; API readiness gates frontend startup.
Model caches use named volumes so restarts do not redownload Hugging Face artifacts.
