"""
Qdrant vector store integration.

Theory recap (Section 1.5, Week 2 Phase 2):
A vector database is not "a database that happens to store arrays" — its
value is the ANN (Approximate Nearest Neighbor) index it builds over
those vectors, letting similarity search run in sub-linear time instead
of brute-force comparing against every stored vector. Qdrant uses HNSW
under the hood; we don't need to implement or tune HNSW internals for
month 1, but we DO need to understand what we're storing and why the
schema (collection config, payload fields) is shaped the way it is.

Design decisions worth understanding, not just copying:

1. ONE COLLECTION PER REPO, not one global collection.
   We name collections `repo_{repo_id}`. This means a query against
   repo A's code can never accidentally retrieve a chunk from repo B.
   You COULD do this with a single global collection plus a metadata
   filter on repo_id — Qdrant supports that — but per-repo collections
   are simpler to reason about, simpler to delete (drop a repo -> drop
   its collection, no filtered-delete needed), and avoid one repo's
   index size degrading another repo's search performance. Revisit this
   if you ever need cross-repo search as a feature — that's a real
   reason to switch to the single-collection-plus-filter design.

2. THE POINT ID is the same as the Postgres Symbol.id.
   This means given a Qdrant search hit, you can immediately look up
   the full symbol (source code, docstring, file path) from Postgres
   with zero extra mapping logic. Vector DBs are good at similarity
   search and bad at being your source of truth for structured data —
   Postgres remains the source of truth; Qdrant is purely a search index
   over it. If you ever need to rebuild the Qdrant index from scratch
   (e.g. after switching embedding models), Postgres has everything
   needed to regenerate it.

3. DISTANCE METRIC: Cosine.
   Matches the theory in 1.4/1.5 — we care about the ANGLE between
   vectors (semantic direction), not raw magnitude. OpenAI's embeddings
   are not pre-normalized to unit length, so we explicitly configure
   Cosine distance rather than Dot product (Dot product similarity
   without normalization conflates magnitude with meaning, which we
   don't want).
"""

from qdrant_client import QdrantClient, models

from app.config import settings
from app.llm_client import get_embedding_model_and_dim

if settings.use_mock_providers or settings.qdrant_url == ":memory:":
    _client = QdrantClient(":memory:")
else:
    try:
        _client = QdrantClient(url=settings.qdrant_url, timeout=30)
    except Exception:
        _client = QdrantClient(":memory:")


_, VECTOR_SIZE = get_embedding_model_and_dim()


def collection_name_for_repo(repo_id: int) -> str:
    return f"repo_{repo_id}"


def ensure_collection(repo_id: int) -> str:
    """
    Creates the Qdrant collection for a repo if it doesn't already exist.
    Idempotent — safe to call every time before writing, rather than
    requiring separate "create" vs "use existing" call sites.
    """
    name = collection_name_for_repo(repo_id)

    existing = [c.name for c in _client.get_collections().collections]
    if name in existing:
        return name

    _client.create_collection(
        collection_name=name,
        vectors_config=models.VectorParams(
            size=VECTOR_SIZE,
            distance=models.Distance.COSINE,
        ),
    )
    return name


def upsert_symbol_vectors(
    repo_id: int,
    symbol_vectors: dict[int, list[float]],
    symbol_payloads: dict[int, dict],
) -> None:
    """
    Writes (or overwrites) vectors for a batch of symbols.

    symbol_payloads carries the METADATA stored alongside each vector —
    this is what Theory 1.5 calls the "payload," and it's what lets
    later queries filter (e.g. "only search within file X") without a
    round-trip to Postgres first. We store a deliberately minimal
    payload here (just enough to render a search result without a DB
    join) — full source code stays in Postgres, fetched by ID when
    actually needed, keeping the Qdrant payload small and the index fast.
    """
    collection = ensure_collection(repo_id)

    points = [
        models.PointStruct(
            id=symbol_id,
            vector=vector,
            payload=symbol_payloads[symbol_id],
        )
        for symbol_id, vector in symbol_vectors.items()
    ]

    # upsert (not insert): re-embedding the same symbol_id after a code
    # change should overwrite the old vector, not create a duplicate
    # point. This is what makes re-ingestion of an updated repo safe to
    # implement later without a separate "delete old vectors first" step.
    _client.upsert(collection_name=collection, points=points)


def delete_repo_collection(repo_id: int) -> None:
    """
    Drops a repo's entire Qdrant collection. Used by the DELETE
    /repos/{id} endpoint for real repo lifecycle management in the
    dashboard. Safe to call even if the collection doesn't exist —
    Qdrant's delete_collection is idempotent in practice for our
    purposes, but we guard explicitly anyway to give a clear code path
    rather than relying on swallowing a possible exception.
    """
    name = collection_name_for_repo(repo_id)
    existing = [c.name for c in _client.get_collections().collections]
    if name in existing:
        _client.delete_collection(collection_name=name)


def search_similar_symbols(
    repo_id: int,
    query_vector: list[float],
    top_k: int = 10,
    symbol_type: str | None = None,
) -> list[models.ScoredPoint]:
    """
    Runs approximate nearest-neighbor search for a query vector against
    one repo's collection. Returns Qdrant's ScoredPoint objects, which
    carry .id (the Postgres Symbol.id), .score (cosine similarity, higher
    = more similar), and .payload (the metadata we stored at upsert time).

    symbol_type filter demonstrates the metadata-filtering capability
    from Theory 1.5 — e.g. "only search class definitions" — combining
    exact filtering with approximate similarity search in one query.
    """
    collection = collection_name_for_repo(repo_id)

    query_filter = None
    if symbol_type is not None:
        query_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="symbol_type",
                    match=models.MatchValue(value=symbol_type),
                )
            ]
        )

    results = _client.query_points(
        collection_name=collection,
        query=query_vector,
        query_filter=query_filter,
        limit=top_k,
    )
    return results.points
