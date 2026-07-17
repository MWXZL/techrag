# Evaluation

## Smoke dataset

The smoke dataset contains five cases over one document and four indexed chunks. It
exists to verify the evaluation pipeline, persistence, filters, abstention, and metric
implementations. It is not statistically meaningful and must not be used as a resume
result.

Create a fresh one-document knowledge base and regenerate Chunk IDs before running it:

```powershell
$setup = uv run python scripts/setup_smoke.py | ConvertFrom-Json
uv run python scripts/run_eval.py `
  --knowledge-base-id $setup.knowledge_base_id `
  --dataset data/eval/smoke.jsonl `
  --mode hybrid
```

The setup step is required because document reindexing intentionally creates new Chunk IDs.

Run IDs and results from 2026-07-17:

| Mode | Run ID | Recall@5 | MRR@10 | nDCG@10 | P50 ms | P95 ms |
|---|---|---:|---:|---:|---:|---:|
| Dense | `efecba18-4326-4c9f-a498-c094e50be3ca` | 1.000 | 0.750 | 0.8155 | 48.36 | 49.38 |
| Hybrid | `c1d9ec23-1151-4648-851a-51c01918a844` | 1.000 | 1.000 | 1.0000 | 51.33 | 54.33 |
| Hybrid + Rerank | `9664fd65-f72b-4b12-86da-b0e8f4242c9f` | 1.000 | 0.875 | 0.9077 | 137.54 | 713.18 |

All three runs produced filter accuracy 1.0, abstention accuracy 1.0, zero ACL
violations, and zero execution errors.

The Cross-Encoder improved some candidate ordering but moved the overview chunk to
rank two for `smoke_overview`. On this tiny corpus, Hybrid therefore outperformed
Hybrid + Rerank.

The Hybrid + Rerank P95 includes model cold-start work.

## Orion 132-case benchmark

The formal benchmark contains 132 reviewed cases over 13 Orion service documents and
78 chunks. Cases cover factual lookup, keyword and error-code search, version and
module filters, ACL behavior, abstention, troubleshooting, and cross-document queries.
The same dataset and retrieval parameters were used for all three modes.

Run IDs and results from 2026-07-17:

| Mode | Run ID | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | P50 ms | P95 ms |
|---|---|---:|---:|---:|---:|---:|---:|
| Dense | `d1e2d2e4-8469-4cfb-97a6-8be1f2529f61` | 0.9417 | 0.9833 | 0.9340 | 0.9427 | 48.37 | 49.17 |
| Hybrid | `ea89c6e2-fe1a-4f20-95ec-d8be5454e6ac` | 1.0000 | 1.0000 | 0.9958 | 0.9896 | 48.48 | 52.84 |
| Hybrid + Rerank | `b28afa41-d8eb-4c15-8455-567445774b58` | 0.9833 | 0.9958 | 0.8611 | 0.8880 | 104.55 | 314.71 |
| Hybrid, no Metadata Filter | `22128b6a-bbff-47f5-a260-9cd32061c2ef` | 0.7958 | 0.9083 | 0.6726 | 0.7130 | 7.48 | 49.79 |

The three production modes achieved filter accuracy 1.0, abstention accuracy 1.0,
zero ACL violations, and zero execution errors. Hybrid is the recommended production default for this
corpus. The configured Cross-Encoder reduced ranking quality and increased latency,
so Rerank remains an optional, replaceable stage rather than a claimed improvement.
This negative result is retained to demonstrate controlled ablation instead of metric
selection. Disabling business Metadata Filters reduced filter accuracy to 0.0909 and
abstention accuracy to 0.0 while ACL violations remained zero. This separates the
quality effect of version/module filtering from the mandatory security filter.

## Running an evaluation

```powershell
uv run python scripts/run_eval.py `
  --knowledge-base-id <uuid> `
  --dataset data/eval/smoke.jsonl `
  --mode hybrid_rerank
```

The API persists run configuration, per-case retrieved chunk IDs, per-case metrics,
errors, and aggregate metrics in PostgreSQL.

## Chunking parameter comparison

`scripts/compare_chunking.py` compares the configured `550/800/100` target/max/overlap
with a compact `300/450/60` configuration. On the Orion corpus both produced the same
78 chunks: each heading section is an atomic 10-24 token unit, so neither configuration
crossed a split boundary. Mean length was 15.72 tokens and maximum length was 24 tokens
for both. The default was retained for longer real documents; no retrieval improvement
is claimed for this benchmark because the indexed text is identical.

```powershell
uv run python -m scripts.compare_chunking
```

## Reproducing the formal benchmark

Generate and ingest the corpus with `scripts/setup_benchmark.py`, then run all modes
against `data/eval/orion_132.jsonl`. The benchmark generator is deterministic and the
API persists run configuration, per-case results, and aggregate metrics for audit.
