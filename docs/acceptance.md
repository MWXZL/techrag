# Final Acceptance

Verified on Windows with Docker Desktop on 2026-07-17.

## Automated gates

| Gate | Result |
|---|---|
| Backend unit tests | 39 passed |
| Ruff | passed |
| Alembic schema check | database at `20260717_0010`, no pending operations |
| Frontend type check and production build | passed |
| Playwright desktop/mobile checks | 2 passed, 2 device-specific skips |
| Docker health | API, frontend, PostgreSQL, and Qdrant healthy |
| Document lifecycle | upload, status, reindex, and delete passed |
| Concurrent SSE | 10/10 connections completed |
| Reproducible smoke evaluation | Recall@5/MRR@10/nDCG@10 = 1.0 |

## Live LLM gates

- Grounded DeepSeek answer returned the expected `E-GW-104` citation.
- Successful SSE emitted `session`, retrieval, citation, token, and `done` events.
- Chat Trace persisted the final Prompt, 428 Tokens, 1242.5 ms first-token latency,
  and 1807.11 ms generation latency.
- Seven exchanges triggered conversation compaction, produced an 83-character summary,
  and retained the configured six recent messages.
- The troubleshooting Agent completed three bounded tool calls and produced three validated
  hypotheses. Its Trace persisted 1935 Tokens, 1030.28 ms first-token latency, and the
  JSON-mode Prompt.
- Chat and Agent Replay both succeeded and linked their source request through `replay_of`.

Request IDs are retained in the development database for inspection:

- Grounded chat: `8ba411fa-c2c3-495f-96cc-b6fba8ae5e70`
- Troubleshooting Agent: `346f87d1-78ac-4218-bfa6-06169183a7e5`
- Chat Replay: `71931d30-15f6-4531-abeb-2813b559c068`
- Agent Replay: `8761f466-33d9-44af-a1fa-cf6bab9be8f9`

## Demo artifact

`docs/demo/techrag-demo.webm` is a 97-second, 1440x900, 25 FPS recording covering the
document console and upload metadata, grounded chat, the live troubleshooting Agent,
Trace inspection, and the 132-case evaluation dashboard.
