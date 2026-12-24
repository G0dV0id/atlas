"""
BM25 keyword search over a repo's symbols.

Theory recap (Section 1.8, Week 3 Phase 3):
Vector search is strong at CONCEPT-level matches but can under-rank exact
matches — if someone searches for the literal function name
`authenticate_user`, a keyword-based ranker will find and rank it very
highly with total confidence, while an embedding search might rank a
different-but-semantically-similar function above it. BM25 is the
classical IR answer to "does this document contain the query terms, and
how distinctively." We run it ALONGSIDE vector search (not instead of),
then fuse both rankings — see hybrid_search.py for the fusion step.

BM25, precisely, as implemented by rank_bm25's BM25Okapi:
For a query with terms q1..qn, and a document D, the score is a sum over
query terms of:

    IDF(qi) * ( f(qi, D) * (k1 + 1) ) / ( f(qi, D) + k1 * (1 - b + b * |D|/avgdl) )

Where:
  f(qi, D)   = how many times term qi appears in document D (term frequency)
  |D|        = length of document D in tokens
  avgdl      = average document length across the whole corpus
  k1         = controls term-frequency saturation (rank_bm25 default 1.5)
               — a term appearing 10 times isn't 10x as relevant as once;
               k1 controls how quickly the marginal value of repeated
               occurrences flattens out.
  b          = controls length normalization (rank_bm25 default 0.75)
               — without this, long documents would score higher just by
               virtue of containing more words, not because they're more
               relevant. b=0 disables length normalization entirely; b=1
               fully normalizes by length.
  IDF(qi)    = inverse document frequency — terms that appear in FEW
               documents across the corpus get weighted MORE heavily,
               because their presence is a more distinctive signal.
               A term appearing in every function (like "return") carries
               almost no discriminating power; a term appearing in only
               3 functions out of 900 is a strong signal.

We don't need to implement this scoring formula ourselves — rank_bm25
does it — but understanding it is what lets you reason about WHY a
result ranked where it did, which matters when you're debugging why
hybrid search returned something unexpected.

Design decision — WHAT TEXT do we index per symbol:
We tokenize on symbol NAME, SIGNATURE, and DOCSTRING — not the full
source code body. This is deliberate: BM25's job in this hybrid system is
to catch EXACT lexical matches (a function name, a specific term someone
typed), not to re-do what vector search already does well (conceptual
matching against code bodies). Indexing full source code would also blow
up the vocabulary with language keywords (`return`, `if`, `self`) that
carry no discriminating signal and would slow down tokenization for
little benefit.
"""

import re
from dataclasses import dataclass

from rank_bm25 import BM25Okapi

from app.models import File, Symbol

# Simple word tokenizer: lowercase, split on non-alphanumeric, plus a
# specific rule for splitting camelCase and snake_case identifiers into
# their constituent words. This matters a lot for code search — a query
# for "authenticate user" should match the identifier
# `authenticate_user` (snake_case) AND `authenticateUser` (camelCase),
# neither of which BM25's default whitespace tokenization would catch on
# its own, since to a naive tokenizer these are single opaque tokens.
_CAMEL_SPLIT_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_NON_WORD_RE = re.compile(r"[^a-zA-Z0-9]+")


def tokenize(text: str) -> list[str]:
    if not text:
        return []
    # Split snake_case / kebab-case / whitespace first
    rough_tokens = _NON_WORD_RE.split(text)
    tokens: list[str] = []
    for tok in rough_tokens:
        if not tok:
            continue
        # Then split camelCase within each rough token
        for sub in _CAMEL_SPLIT_RE.split(tok):
            if sub:
                tokens.append(sub.lower())
    return tokens


@dataclass
class BM25Index:
    """
    Holds a fitted BM25 index plus the symbol_ids in the SAME ORDER as
    the corpus it was fit on — BM25Okapi.get_scores returns scores in
    corpus order, not tagged with any identifier, so we must keep this
    ordering ourselves to map scores back to symbol_ids afterward.
    """

    bm25: BM25Okapi | None
    symbol_ids: list[int]


def build_bm25_index(rows: list[tuple[Symbol, File]]) -> BM25Index:
    """
    Builds a BM25 index from (Symbol, File) rows — same shape as what
    embed_pipeline.py already queries from Postgres, so this can share
    the same query in the orchestrator (see hybrid_search.py).
    """
    symbol_ids: list[int] = []
    tokenized_corpus: list[list[str]] = []

    for symbol, file in rows:
        text_parts: list[str] = [str(symbol.name)]
        if symbol.parent_class:
            text_parts.append(str(symbol.parent_class))
        if symbol.signature:
            text_parts.append(str(symbol.signature))
        if symbol.docstring:
            text_parts.append(str(symbol.docstring))

        tokens = tokenize(" ".join(text_parts))
        tokenized_corpus.append(tokens)
        symbol_ids.append(int(symbol.id))

    if not tokenized_corpus:
        return BM25Index(bm25=None, symbol_ids=[])

    bm25 = BM25Okapi(tokenized_corpus)
    return BM25Index(bm25=bm25, symbol_ids=symbol_ids)


def bm25_search(index: BM25Index, query: str, top_k: int = 20) -> list[tuple[int, float]]:
    """
    Returns [(symbol_id, score), ...] sorted by descending BM25 score,
    truncated to top_k. Scores are NOT normalized to [0,1] — BM25 scores
    are unbounded and only meaningful in relative (ranked) terms, which
    is exactly what Reciprocal Rank Fusion needs (see hybrid_search.py) —
    RRF uses RANK POSITION, not raw score magnitude, which sidesteps the
    problem of BM25 and cosine-similarity scores living on totally
    different, incomparable scales.
    """
    if index.bm25 is None or not index.symbol_ids:
        return []

    query_tokens = tokenize(query)
    scores = index.bm25.get_scores(query_tokens)

    scored = list(zip(index.symbol_ids, scores))
    scored.sort(key=lambda pair: pair[1], reverse=True)
    return scored[:top_k]
