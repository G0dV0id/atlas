"""
Orchestrates Week 2: read Symbol rows for a repo out of Postgres, build
composite embedding text (Theory 1.4), call the embedding API, and write
vectors + a lightweight payload into Qdrant.

This is deliberately a SEPARATE pipeline from Week 1's ingest_repository,
not fused into it. Reasons this separation matters, not just tidiness:

  - Embedding costs money (API calls) and Week 1 parsing doesn't. You
    want to be able to re-run parsing (e.g. after fixing a parser bug)
    without accidentally re-spending on embeddings, and vice versa —
    re-embed with a different composite-text format without re-cloning
    and re-parsing the whole repo.
  - It makes the repo.status state machine meaningful: "parsing" ->
    "ready" (Week 1) is a genuinely different stage from "embedding" ->
    "indexed" (Week 2). Fusing them into one giant function would hide
    that these are different concerns with different failure modes and
    different costs.
"""

import logging

from sqlalchemy.orm import Session

from app.embeddings import EmbeddingInput, build_embedding_text, embed_symbols
from app.models import File, Repo, Symbol
from app.vectorstore import upsert_symbol_vectors

logger = logging.getLogger("atlas.embed_pipeline")


def embed_repository(db: Session, repo_id: int) -> None:
    repo = db.get(Repo, repo_id)
    if repo is None:
        logger.error(f"embed_repository called with unknown repo_id={repo_id}")
        return

    if repo.status != "ready":
        # Guard against embedding a repo that hasn't finished Week 1
        # parsing yet — this would silently embed a partial symbol set
        # and give you a confusingly incomplete index with no error.
        logger.error(f"repo={repo_id} not ready for embedding (status={repo.status})")
        return

    repo.status = "embedding"
    db.commit()

    try:
        # Join Symbol -> File so we have file.path for the composite
        # text without an N+1 query per symbol.
        rows = (
            db.query(Symbol, File)
            .join(File, Symbol.file_id == File.id)
            .filter(File.repo_id == repo_id)
            .all()
        )

        embedding_inputs = [
            EmbeddingInput(symbol_id=symbol.id, text=build_embedding_text(symbol, file))
            for symbol, file in rows
        ]

        logger.info(f"repo={repo_id} embedding {len(embedding_inputs)} symbols")
        vectors = embed_symbols(embedding_inputs)

        # Build the Qdrant payload per symbol — deliberately minimal
        # (see vectorstore.py docstring for why): just enough to render
        # a search result card without a Postgres round-trip.
        payloads = {
            symbol.id: {
                "symbol_id": symbol.id,
                "symbol_type": symbol.symbol_type,
                "name": symbol.name,
                "parent_class": symbol.parent_class,
                "file_path": file.path,
                "start_line": symbol.start_line,
                "end_line": symbol.end_line,
                "signature": symbol.signature,
            }
            for symbol, file in rows
        }

        upsert_symbol_vectors(repo_id, vectors, payloads)

        repo.status = "indexed"
        db.commit()
        logger.info(f"repo={repo_id} embedding complete: {len(vectors)} vectors indexed")

    except Exception:
        logger.exception(f"Embedding failed for repo_id={repo_id}")
        repo.status = "failed"
        db.commit()
        raise
