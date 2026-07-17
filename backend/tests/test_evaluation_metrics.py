import math

from backend.app.evaluation.metrics import (
    aggregate_metrics,
    percentile,
    retrieval_case_metrics,
)


def test_retrieval_metrics_use_binary_relevance() -> None:
    metrics = retrieval_case_metrics(
        ["relevant-a", "relevant-b"],
        ["wrong", "relevant-b", "other", "relevant-a"],
    )

    assert metrics["recall_at_5"] == 1.0
    assert metrics["recall_at_10"] == 1.0
    assert metrics["mrr_at_10"] == 0.5
    expected_dcg = 1 / math.log2(3) + 1 / math.log2(5)
    expected_idcg = 1 + 1 / math.log2(3)
    assert metrics["ndcg_at_10"] == expected_dcg / expected_idcg


def test_no_answer_case_is_excluded_from_retrieval_metrics() -> None:
    assert retrieval_case_metrics([], []) == {}


def test_aggregate_and_percentiles_are_deterministic() -> None:
    aggregate = aggregate_metrics([{"recall_at_5": 1.0, "mrr_at_10": 0.5}, {"recall_at_5": 0.0}])

    assert aggregate == {"mrr_at_10": 0.5, "recall_at_5": 0.5}
    assert percentile([10, 20, 30, 40], 0.5) == 25.0
    assert percentile([10, 20, 30, 40], 0.95) == 38.5
