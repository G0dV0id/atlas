"""
Orchestrates hybrid search: run vector search AND BM25 search for the
same query, fuse with RRF, return a single ranked list with full symbol
metadata attached.

Design note on WHERE the BM25 index lives:
Unlike Qdrant (a persistent, purpose-built index), our BM25 index
(bm25_search.py) is an in-memory rank_bm25 object with no built-in
persistence. Rebuilding it from Postgres on every single query would be
wasteful for a repo with thousands of symbols. For month 1, we accept a
simple tradeoff: build the BM25 index ONCE per process and cache it in
memory, keyed by repo_id, invalidating the cache only when you
re-ingest/re-embed a repo. This is NOT how you'd do it in a
multi-worker-process production deployment (each worker process would
have its OWN cache, and they could disagree) — a proper fix there is a
dedicated search engine (Elasticsearch/OpenSearch/Postgres full-text
search with its own persisted index), which is a reasonable future
upgrade once this becomes a real bottleneck. Naming this tradeoff
explicitly, rather than hiding it, is the point — don't mistake a
process-local cache for a distributed-systems-correct solution.
"""

import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.bm25_search import BM25Index, bm25_search, build_bm25_index
from app.embeddings import _embed_batch_raw
from app.models import File, Symbol
from app.rrf import reciprocal_rank_fusion
from app.vectorstore import search_similar_symbols
from app.reranker import rerank_results

logger = logging.getLogger("atlas.hybrid_search")

# Process-local cache: repo_id -> BM25Index. See module docstring for the
# tradeoff this represents.
_bm25_cache: dict[int, BM25Index] = {}


def _get_or_build_bm25_index(db: Session, repo_id: int) -> BM25Index:
    if repo_id in _bm25_cache:
        return _bm25_cache[repo_id]

    rows = (
        db.query(Symbol, File)
        .join(File, Symbol.file_id == File.id)
        .filter(File.repo_id == repo_id)
        .all()
    )
    index = build_bm25_index(rows)
    _bm25_cache[repo_id] = index
    logger.info(f"repo={repo_id} BM25 index built ({len(rows)} symbols)")
    return index


def invalidate_bm25_cache(repo_id: int) -> None:
    """Call this after re-ingesting/re-embedding a repo so the next
    search rebuilds the BM25 index against fresh data."""
    _bm25_cache.pop(repo_id, None)


@dataclass
class HybridResult:
    symbol_id: int
    rrf_score: float
    vector_rank: int | None
    bm25_rank: int | None
    symbol_type: str
    name: str
    parent_class: str | None
    file_path: str
    start_line: int
    end_line: int
    signature: str | None
    docstring: str | None
    source_code: str


def hybrid_search(
    db: Session,
    repo_id: int,
    question: str,
    vector_top_k: int = 20,
    bm25_top_k: int = 20,
    final_top_k: int = 10,
) -> list[HybridResult]:
    """
    Runs both retrieval systems, fuses via RRF, and hydrates the top
    final_top_k results with full symbol data from Postgres (source
    code, docstring — fields we deliberately DON'T store in Qdrant's
    payload, see vectorstore.py, so we fetch them here at query time
    for however many results we're actually going to hand to the LLM).

    We ask each individual system for MORE results than we ultimately
    return (vector_top_k=20, bm25_top_k=20, final_top_k=10) — this gives
    RRF a wider pool to fuse over, so a symbol that's mediocre-but-present
    in both rankings has a chance to surface above a symbol that's #1 in
    only one ranking, per the RRF behavior demonstrated in rrf.py.
    """
    query_vector = _embed_batch_raw([question])[0]
    vector_hits = search_similar_symbols(repo_id, query_vector, top_k=vector_top_k)
    vector_ranked_ids = [hit.id for hit in vector_hits]

    bm25_index = _get_or_build_bm25_index(db, repo_id)
    bm25_hits = bm25_search(bm25_index, question, top_k=bm25_top_k)
    bm25_ranked_ids = [symbol_id for symbol_id, _score in bm25_hits]

    fused = reciprocal_rank_fusion(vector_ranked_ids, bm25_ranked_ids)
    # Give the reranker a wider pool to choose from
    top_fused = fused[:final_top_k * 2]

    # Hydrate: one query to Postgres for all needed symbols, not N
    # separate queries — avoid an N+1 pattern here.
    symbol_ids = [r.symbol_id for r in top_fused]
    rows = (
        db.query(Symbol, File)
        .join(File, Symbol.file_id == File.id)
        .filter(Symbol.id.in_(symbol_ids))
        .all()
    )
    by_id = {symbol.id: (symbol, file) for symbol, file in rows}

    results = []
    for r in top_fused:
        if r.symbol_id not in by_id:
            # Can happen if a symbol was deleted between index build and
            # query — skip rather than crash the whole request.
            continue
        symbol, file = by_id[r.symbol_id]
        results.append(HybridResult(
            symbol_id=r.symbol_id,
            rrf_score=r.rrf_score,
            vector_rank=r.vector_rank,
            bm25_rank=r.bm25_rank,
            symbol_type=symbol.symbol_type,
            name=symbol.name,
            parent_class=symbol.parent_class,
            file_path=file.path,
            start_line=symbol.start_line,
            end_line=symbol.end_line,
            signature=symbol.signature,
            docstring=symbol.docstring,
            source_code=symbol.source_code,
        ))

    results = rerank_results(question, results, top_k=final_top_k)
    return results
