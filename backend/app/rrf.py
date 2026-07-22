"""
Reciprocal Rank Fusion (RRF) — combines the BM25 ranking and the vector
search ranking into a single ranked list.

Theory recap (Section 1.8, Week 3 Phase 3):
We have two rankings of the same underlying set of symbols, produced by
two INCOMPARABLE scoring systems — BM25 scores are unbounded and
corpus-dependent, cosine similarity is bounded in [-1, 1] but has a
totally different distribution. You cannot just average or weight-sum
these two raw scores together in any principled way without a lot of
careful calibration.

RRF sidesteps this entirely by throwing away raw scores and using only
RANK POSITION. For each symbol, in each ranking it appears in:

    rrf_contribution = 1 / (k + rank)

where rank is 1-indexed (the top result has rank=1) and k is a constant
(60 is the standard default from the original RRF paper — Cormack et al.,
2009 — and works well without tuning in most cases). Sum the
contributions across both rankings (a symbol that appears in only one
ranking just gets one contribution, not zero), then sort descending by
total score.

Why 1/(k+rank) specifically, intuitively: it's a smoothly decaying
function of rank — the #1 result contributes much more than the #2
result, which contributes more than #3, and so on, but the DIFFERENCE
between consecutive ranks shrinks as rank grows. The constant k softens
the curve so that rank 1 isn't absurdly dominant over rank 2 (without k,
1/rank would make rank 1 contribute infinitely more than a large rank).
This means a symbol that ranks #2 in vector search AND #3 in BM25 (i.e.,
both systems agree it's highly relevant) will typically outrank a symbol
that ranks #1 in only ONE of the two systems and doesn't appear at all in
the other — which is exactly the "both systems agree" signal we want
hybrid search to reward.
"""

from dataclasses import dataclass

RRF_K = 60


@dataclass
class FusedResult:
    symbol_id: int
    rrf_score: float
    vector_rank: int | None   # 1-indexed rank in vector search results, None if absent
    bm25_rank: int | None     # 1-indexed rank in BM25 results, None if absent


def reciprocal_rank_fusion(
    vector_ranked_ids: list[int],
    bm25_ranked_ids: list[int],
    k: int = RRF_K,
) -> list[FusedResult]:
    """
    Both input lists are symbol_ids already sorted best-first by their
    respective systems (vector search: descending cosine similarity;
    BM25: descending BM25 score — the raw scores themselves are NOT
    passed in here, deliberately, since RRF only needs rank position).
    """
    scores: dict[int, float] = {}
    vector_ranks: dict[int, int] = {}
    bm25_ranks: dict[int, int] = {}

    for rank, symbol_id in enumerate(vector_ranked_ids, start=1):
        scores[symbol_id] = scores.get(symbol_id, 0.0) + 1.0 / (k + rank)
        vector_ranks[symbol_id] = rank

    for rank, symbol_id in enumerate(bm25_ranked_ids, start=1):
        scores[symbol_id] = scores.get(symbol_id, 0.0) + 1.0 / (k + rank)
        bm25_ranks[symbol_id] = rank

    fused = [
        FusedResult(
            symbol_id=symbol_id,
            rrf_score=score,
            vector_rank=vector_ranks.get(symbol_id),
            bm25_rank=bm25_ranks.get(symbol_id),
        )
        for symbol_id, score in scores.items()
    ]
    fused.sort(key=lambda r: r.rrf_score, reverse=True)
    return fused
