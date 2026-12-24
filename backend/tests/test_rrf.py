"""
Unit tests for Reciprocal Rank Fusion (RRF).
"""

from app.rrf import RRF_K, reciprocal_rank_fusion


def test_rrf_overlapping_rankings():
    # List A and List B
    vector_ids = [101, 102, 103, 104]
    bm25_ids = [102, 105, 101, 106]

    fused = reciprocal_rank_fusion(vector_ids, bm25_ids, k=60)

    assert len(fused) == 6
    # 101 and 102 should be the top 2 because they are in both rankings
    top_two = {fused[0].symbol_id, fused[1].symbol_id}
    assert top_two == {101, 102}

    # Verify score calculation formula: 1/(k + rank)
    # 102 rank in vector is 2, rank in bm25 is 1 -> 1/62 + 1/61
    item_102 = next(item for item in fused if item.symbol_id == 102)
    expected_score_102 = (1.0 / (60 + 2)) + (1.0 / (60 + 1))
    assert abs(item_102.rrf_score - expected_score_102) < 1e-6
    assert item_102.vector_rank == 2
    assert item_102.bm25_rank == 1


def test_rrf_disjoint_rankings():
    vector_ids = [1, 2, 3]
    bm25_ids = [4, 5, 6]

    fused = reciprocal_rank_fusion(vector_ids, bm25_ids, k=60)
    assert len(fused) == 6
    # Equal top ranks: rank 1 in vector (1/61) vs rank 1 in bm25 (1/61)
    # Scores for rank 1 should be equal
    scores = {f.symbol_id: f.rrf_score for f in fused}
    assert abs(scores[1] - scores[4]) < 1e-6


def test_rrf_empty_lists():
    assert reciprocal_rank_fusion([], []) == []

    # One empty
    res = reciprocal_rank_fusion([1, 2], [])
    assert len(res) == 2
    assert res[0].symbol_id == 1
    assert res[0].vector_rank == 1
    assert res[0].bm25_rank is None


def test_rrf_default_k_constant():
    assert RRF_K == 60
