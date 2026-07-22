"""
Query-time retrieval: given a natural-language question, return the most
relevant symbols from a repo.

Theory recap (Section 1.6, Week 2 Phase 2 "definition of done"):
This is intentionally the FULL retrieval loop with NO LLM call yet — per
the build plan, Week 2's job is to prove retrieval quality on its own,
by manually reading the returned chunks and judging relevance yourself.
Wiring in the LLM (Week 3) BEFORE you've verified retrieval quality means
that if the final answer is bad, you won't know whether the problem is
"retrieval found the wrong code" or "the LLM misused good context" — two
completely different bugs requiring different fixes. Keep them separable.

The embedding model used for the QUERY must be the exact same model used
to embed the SYMBOLS (text-embedding-3-small in both cases) — this is
non-negotiable, restated from Theory 1.6 step 2. Different embedding
models produce vectors in different, incompatible spaces; comparing a
query vector from model A against document vectors from model B produces
meaningless similarity scores, not just "slightly worse" ones.
"""

from dataclasses import dataclass

from app.embeddings import _embed_batch_raw
from app.vectorstore import search_similar_symbols


@dataclass
class RetrievedSymbol:
    symbol_id: int
    score: float
    symbol_type: str
    name: str
    parent_class: str | None
    file_path: str
    start_line: int
    end_line: int
    signature: str | None


def retrieve(repo_id: int, question: str, top_k: int = 10) -> list[RetrievedSymbol]:
    """
    Embeds `question` and returns the top_k most similar symbols from
    the given repo's Qdrant collection, ranked by cosine similarity.

    Note we call _embed_batch_raw directly (a single-item batch) rather
    than adding a separate "embed one query" function — reusing the exact
    same code path that embeds document text for embedding query text is
    a deliberate choice: it guarantees we can never accidentally apply
    different preprocessing to queries vs documents, which is a subtle
    but real source of retrieval-quality bugs in RAG systems.
    """
    query_vector = _embed_batch_raw([question])[0]

    hits = search_similar_symbols(repo_id, query_vector, top_k=top_k)

    return [
        RetrievedSymbol(
            symbol_id=hit.id,
            score=hit.score,
            symbol_type=hit.payload["symbol_type"],
            name=hit.payload["name"],
            parent_class=hit.payload.get("parent_class"),
            file_path=hit.payload["file_path"],
            start_line=hit.payload["start_line"],
            end_line=hit.payload["end_line"],
            signature=hit.payload.get("signature"),
        )
        for hit in hits
    ]
