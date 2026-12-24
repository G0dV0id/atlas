"""
Unit tests for BM25 keyword search, tokenization, and indexing.
"""

from app.bm25_search import BM25Index, bm25_search, build_bm25_index, tokenize
from app.models import File, Symbol


def test_tokenize_comprehensive():
    sample = "authenticateUser verify_password calculateTaxRate"
    tokens = tokenize(sample)

    expected_subtokens = {"authenticate", "user", "verify", "password", "calculate", "tax", "rate"}
    for exp in expected_subtokens:
        assert exp in tokens


def test_tokenize_empty_and_special():
    assert tokenize("") == []
    assert tokenize("   !@#$%^&*()_+=-`~ ") == []


def test_build_bm25_index_and_search():
    file1 = File(id=1, repo_id=1, path="src/auth/login.py", language="python", content="")
    file2 = File(id=2, repo_id=1, path="src/utils/math.py", language="python", content="")
    file3 = File(id=3, repo_id=1, path="src/db/repo.py", language="python", content="")

    sym1 = Symbol(
        id=10,
        file_id=1,
        symbol_type="function",
        name="authenticate_user",
        parent_class="AuthService",
        signature="def authenticate_user(username: str, password: str)",
        docstring="Verifies credentials against hashed database records.",
        source_code="def authenticate_user(username, password):\n    pass",
        calls=[],
    )
    sym2 = Symbol(
        id=20,
        file_id=2,
        symbol_type="function",
        name="compute_cosine_similarity",
        parent_class=None,
        signature="def compute_cosine_similarity(vec_a, vec_b)",
        docstring="Calculates cosine angle between two vectors.",
        source_code="def compute_cosine_similarity(vec_a, vec_b):\n    pass",
        calls=[],
    )
    sym3 = Symbol(
        id=30,
        file_id=3,
        symbol_type="function",
        name="execute_sql_query",
        parent_class=None,
        signature="def execute_sql_query(query: str)",
        docstring="Executes database transactions.",
        source_code="def execute_sql_query(query):\n    pass",
        calls=[],
    )

    index = build_bm25_index([(sym1, file1), (sym2, file2), (sym3, file3)])
    assert isinstance(index, BM25Index)
    assert len(index.symbol_ids) == 3

    # Query for auth
    auth_hits = bm25_search(index, "authentication password verification", top_k=2)
    assert len(auth_hits) > 0
    assert auth_hits[0][0] == 10

    # Query for math
    math_hits = bm25_search(index, "cosine angle vectors", top_k=2)
    assert len(math_hits) > 0
    assert math_hits[0][0] == 20


def test_bm25_search_top_k_and_filtering():
    file = File(id=1, repo_id=1, path="main.py", language="python", content="")
    symbols = [(Symbol(id=i, file_id=1, symbol_type="function", name=f"func_{i}", parent_class=None, signature=None, docstring="common word keyword", source_code="", calls=[]), file) for i in range(10)]
    index = build_bm25_index(symbols)
    hits = bm25_search(index, "keyword", top_k=3)
    assert len(hits) == 3
