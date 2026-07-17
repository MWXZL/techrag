# Demo Script

Target duration: 2-3 minutes.

## 0:00-0:20 - Start and architecture

Show `docker compose ps`, then open `http://localhost:5173` and the architecture diagram.
State that PostgreSQL stores auditable business data while Qdrant performs Dense and
Sparse retrieval with ACL enforced before recall.

## 0:20-0:50 - Ingest a versioned document

Open **文档**, select **上传文档**, and upload a Markdown or PDF file with:

- document type: `technical_guide`
- project: `orion`
- module: `gateway`
- version: `2.1`
- status: `active`
- visibility: `public`

Open the document row. Show title paths, Chunk text, token counts, ingestion duration,
Reindex, and Delete. Mention SHA-256 duplicate detection and same-filename updates.

## 0:50-1:25 - Grounded question and citation

Open **问答** and ask:

> Gateway 报告 E-GW-104 时应检查什么？请给出来源。

Show SSE state changes, answer citation chips, then open a citation to display document,
heading path, source text, retrieval score, and rerank score. If no LLM key is configured,
use a no-answer query to demonstrate deterministic refusal and show the retrieval API in
`/docs` for evidence retrieval.

## 1:25-1:55 - Troubleshooting Agent

Open **排障 Agent** and submit:

> Gateway 在 v2.1 出现 E-GW-104，并伴随 upstream connection reset，如何排查？

Show the bounded five-step limit, structured plan, and expandable tool arguments/results.
Point out the four registered tools and persisted tool latency/status.

## 1:55-2:25 - Trace and Replay

Open **观测与评测**, select the latest Trace, and show:

- original and rewritten query
- business filters
- Dense/Sparse ranks and scores
- RRF and Rerank scores
- retrieval/total latency
- tool calls and error code

Click **Replay** and show the new request ID plus `replay_of` source request.

## 2:25-2:55 - Evaluation and deployment

Open **Eval** and compare the four Orion runs. Highlight:

- Hybrid MRR@10: `0.9958`, P95: `52.84 ms`
- Dense MRR@10: `0.9340`
- Hybrid + Rerank MRR@10: `0.8611`
- no Metadata Filter MRR@10: `0.6726`, filter accuracy: `9.09%`
- all production runs: zero ACL violations

Close with `docker compose up -d --build`, `35 passed`, and the desktop/mobile Playwright
checks. Do not claim Rerank improved this corpus; the measured result shows the opposite.
