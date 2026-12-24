from app.bm25_search import bm25_search, build_bm25_index, tokenize
from app.models import File, Symbol
from app.rrf import reciprocal_rank_fusion


def test_tokenize_camel_and_snake_case():
    text = "authenticateUser verify_password getHTTPResponse"
    tokens = tokenize(text)
    assert "authenticate" in tokens
    assert "user" in tokens
    assert "verify" in tokens
    assert "password" in tokens
    assert "get" in tokens


def test_bm25_search_scoring():
    file = File(id=1, repo_id=1, path="src/auth.py", language="python", content="")
    sym1 = Symbol(id=101, file_id=1, symbol_type="function", name="login_user", parent_class=None, signature="def login_user()", docstring="Authenticates user credentials", source_code="", calls=[])
    sym2 = Symbol(id=102, file_id=1, symbol_type="function", name="logout_user", parent_class=None, signature="def logout_user()", docstring="Ends user session", source_code="", calls=[])
    sym3 = Symbol(id=103, file_id=1, symbol_type="function", name="calculate_tax", parent_class=None, signature="def calculate_tax()", docstring="Financial computation", source_code="", calls=[])

    index = build_bm25_index([(sym1, file), (sym2, file), (sym3, file)])
    results = bm25_search(index, "login credentials", top_k=2)

    assert len(results) > 0
    top_symbol_id, top_score = results[0]
    assert top_symbol_id == 101
    assert top_score > 0


def test_bm25_empty_corpus():
    index = build_bm25_index([])
    assert index.bm25 is None
    results = bm25_search(index, "anything", top_k=5)
    assert results == []


def test_reciprocal_rank_fusion():
    vector_ranked = [1, 2, 3, 4]
    bm25_ranked = [2, 1, 5, 6]

    fused = reciprocal_rank_fusion(vector_ranked, bm25_ranked, k=60)
    top_ids = [r.symbol_id for r in fused]

    # Both 1 and 2 appear near the top of both lists, so they should lead
    assert top_ids[0] in (1, 2)
    assert top_ids[1] in (1, 2)
    assert len(fused) == 6
