# Atlas — Theory Reference

This documents *why* the system is built the way it is, module by
module. See the main `README.md` for *how to run it*. Each section below
maps directly to the file(s) implementing it.

## 1. The core problem (`ingest.py`, `parser.py`, `embeddings.py`, `hybrid_search.py`)

An LLM has never seen your private repo and has a limited context
window — you can't paste a whole codebase into a prompt. So the
engineering problem is: **given a question, find the small subset of the
codebase that's actually relevant, and hand only that to the LLM.**
Every module in this system exists to solve that one problem well.

## 2. Why AST-based chunking, not character-count chunking (`parser.py`)

Splitting a file into fixed-size chunks routinely cuts a function in
half, producing a chunk that embeds to a meaningless vector. Tree-sitter
parses source into an Abstract Syntax Tree — a structural representation
of the code — and we chunk along AST boundaries (one chunk per
function/class/method), so every chunk is a semantically complete unit.
This is the single highest-leverage decision in the whole retrieval
pipeline.

## 3. Embeddings and cosine similarity (`embeddings.py`)

An embedding model maps text to a vector such that semantically similar
text maps to nearby vectors, measured by cosine similarity — the angle
between two vectors, not their length. We embed a **composite string**
per symbol (file path + class + signature + docstring + code), not bare
code, because natural-language signal about *intent* often lives more in
the docstring and name than in raw syntax.

## 4. Vector search and Qdrant (`vectorstore.py`)

Brute-force comparing a query vector against every stored vector is
O(n) — too slow at scale. Qdrant builds an HNSW (Hierarchical Navigable
Small World) index enabling sub-linear approximate nearest-neighbor
search, trading a small amount of accuracy for large speed gains. We use
one Qdrant collection per repo (not one global collection with a
filter) so a query against repo A can never retrieve from repo B, and so
deleting a repo is a single `delete_collection` call.

## 5. Hybrid search: BM25 + vector search + RRF (`bm25_search.py`, `rrf.py`, `hybrid_search.py`)

Vector search is strong at conceptual matches but can under-rank exact
matches — a query for the literal function name `authenticate_user`
should find it with total confidence, which BM25 (a classical keyword
relevance algorithm) guarantees far more reliably than embeddings alone.
We run both systems and combine their rankings with **Reciprocal Rank
Fusion**: for each result, sum `1/(k+rank)` across whichever ranking(s)
it appears in (k=60, the standard constant). This uses only rank
position, not raw scores — sidestepping the problem that BM25 scores and
cosine similarities live on incomparable scales. A result that both
systems agree on outranks a result that's #1 in only one system.

## 6. Citation-grounding (`generation.py`)

Trusting "the model said it cited something" isn't good enough for a
code tool. Each retrieved chunk gets a small integer ID (`[1]`, `[2]`)
in the prompt; the model is instructed to cite using these markers; the
response is parsed for `[N]` patterns and **cross-referenced against the
actual set of IDs sent** — any marker the model produces that wasn't
actually in the prompt is dropped before being shown to the user. This
is what makes citations verifiable rather than merely claimed.

## 7. Dead-code detection (`dead_code.py`)

A name-based heuristic: cross-reference every symbol's extracted call
names against the set of all called names repo-wide. This is explicitly
**not** sound analysis — it has no import/scope resolution, so
framework entry points, dynamic dispatch, and externally-called code all
produce expected false positives. Presented as a review list for a
human, never as ground truth.

## 8. LLM review and folder summaries (`review.py`, `summarize.py`)

Both reuse the retrieval-then-generate pattern rather than being new
infrastructure. Review is pattern-matching by a language model, not
real static analysis (no data-flow/taint tracking like CodeQL/Semgrep) —
useful first-pass triage, not a substitute for either a real analyzer or
a human reviewer. Folder summaries send every symbol's signature +
docstring (not full source, to bound token cost) for a folder and ask
for a 3-5 sentence responsibility summary.

## Deliberately out of scope for this build

- **Neo4j knowledge graph / real call resolution** — resolving a call
  expression to the specific function it refers to requires understanding
  imports, aliasing, and scope; a correct implementation is a genuine
  standalone project, not a quick addition.
- **CodeQL/Semgrep integration** — real static analyzers with their own
  query languages; integrating one properly is "learn a new tool deeply,"
  not a bolt-on feature.
- **Re-ranking** — a second, more precise model scoring retrieved
  candidates before generation. Worth learning about; not essential for
  a correct first version of hybrid search.
