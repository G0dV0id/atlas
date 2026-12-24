from app.generation import _parse_and_verify_citations
from app.hybrid_search import HybridResult


def test_parse_and_verify_citations():
    results = [
        HybridResult(
            symbol_id=10,
            rrf_score=0.9,
            vector_rank=1,
            bm25_rank=1,
            symbol_type="function",
            name="authenticate_user",
            parent_class=None,
            file_path="src/auth.py",
            start_line=1,
            end_line=20,
            signature="def authenticate_user()",
            docstring="",
            source_code="pass",
        ),
        HybridResult(
            symbol_id=20,
            rrf_score=0.8,
            vector_rank=2,
            bm25_rank=2,
            symbol_type="class",
            name="SessionManager",
            parent_class=None,
            file_path="src/session.py",
            start_line=5,
            end_line=50,
            signature="class SessionManager",
            docstring="",
            source_code="pass",
        ),
    ]

    answer_text = "Authentication is handled in [1], while sessions are managed in [2]. There is also hallucinated [99]."
    grounded = _parse_and_verify_citations(answer_text, results)

    assert len(grounded.citations) == 2
    assert grounded.citations[0].marker == 1
    assert grounded.citations[0].symbol_id == 10
    assert grounded.citations[0].file_path == "src/auth.py"

    assert grounded.citations[1].marker == 2
    assert grounded.citations[1].symbol_id == 20
    assert grounded.citations[1].file_path == "src/session.py"

    # [99] should be detected as unverified and excluded from valid citations
    assert 99 in grounded.unverified_markers
