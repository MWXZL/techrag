import math
from statistics import mean


def retrieval_case_metrics(relevant_ids: list[str], retrieved_ids: list[str]) -> dict[str, float]:
    relevant = set(relevant_ids)
    if not relevant:
        return {}
    return {
        "recall_at_5": _recall(relevant, retrieved_ids[:5]),
        "recall_at_10": _recall(relevant, retrieved_ids[:10]),
        "mrr_at_10": _mrr(relevant, retrieved_ids[:10]),
        "ndcg_at_10": _ndcg(relevant, retrieved_ids[:10]),
    }


def aggregate_metrics(cases: list[dict[str, float]]) -> dict[str, float]:
    keys = sorted({key for case in cases for key in case})
    return {key: round(mean(case[key] for case in cases if key in case), 6) for key in keys}


def percentile(values: list[float], percentile_value: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = (len(ordered) - 1) * percentile_value
    lower = math.floor(rank)
    upper = math.ceil(rank)
    if lower == upper:
        return round(ordered[lower], 2)
    weight = rank - lower
    return round(ordered[lower] * (1 - weight) + ordered[upper] * weight, 2)


def _recall(relevant: set[str], retrieved: list[str]) -> float:
    return len(relevant.intersection(retrieved)) / len(relevant)


def _mrr(relevant: set[str], retrieved: list[str]) -> float:
    for rank, chunk_id in enumerate(retrieved, start=1):
        if chunk_id in relevant:
            return 1.0 / rank
    return 0.0


def _ndcg(relevant: set[str], retrieved: list[str]) -> float:
    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank, chunk_id in enumerate(retrieved, start=1)
        if chunk_id in relevant
    )
    ideal_count = min(len(relevant), len(retrieved), 10)
    if ideal_count == 0:
        return 0.0
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_count + 1))
    return dcg / ideal
