from backend.app.rerank.flashrank import FlashRankReranker
from backend.app.vectorstore.models import SearchHit


class RankerStub:
    def rerank(self, request: object) -> list[dict[str, object]]:
        del request
        return [
            {"id": 1, "score": 0.91},
            {"id": 0, "score": 0.32},
        ]


async def test_cross_encoder_reorders_candidates_and_preserves_retrieval_score() -> None:
    reranker = FlashRankReranker(model_name="unused", cache_dir="unused")
    reranker._ranker = RankerStub()  # type: ignore[assignment]
    hits = [
        SearchHit(
            chunk_id="00000000-0000-0000-0000-000000000001",
            document_id="00000000-0000-0000-0000-000000000011",
            score=0.8,
            retrieval_score=0.8,
            payload={"content": "generic timeout documentation"},
        ),
        SearchHit(
            chunk_id="00000000-0000-0000-0000-000000000002",
            document_id="00000000-0000-0000-0000-000000000012",
            score=0.7,
            retrieval_score=0.7,
            payload={"content": "tool call timeout is 30 seconds"},
        ),
    ]

    ranked = await reranker.rerank(query="tool call timeout", hits=hits, limit=2)

    assert ranked[0].chunk_id == hits[1].chunk_id
    assert ranked[0].retrieval_score == 0.7
    assert ranked[0].rerank_score == 0.91
    assert ranked[0].score == 0.91
