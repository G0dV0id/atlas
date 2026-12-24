"""
Embedding generation for extracted symbols.

Theory recap (Section 1.4, Week 2 Phase 1):
We embed one vector PER SYMBOL, not per file — this is the payoff of the
AST-based chunking from Week 1. Each symbol's embedding is computed from
a COMPOSITE STRING, not just the raw source code. The composite string
gives the embedding model more signal about what the code IS and WHERE it
lives, which measurably improves retrieval quality over embedding bare
code — a query like "how does login work" needs to match on CONCEPT, and
concept-level signal often lives more in the docstring, the function
name, and the file path than in raw syntax.

Why we build the composite string as we do (see build_embedding_text):
  1. file path first — gives the model architectural context
     ("this is in auth/", not just "some Afunction")
  2. parent class (if any) — a method named `login` inside `AuthService`
     is a very different search target than a bare `login` function
  3. signature — the name + parameters carry a lot of semantic weight
     without even reading the body
  4. docstring — usually the highest-density natural-language signal
     about intent, when present
  5. source code — the ground truth, included last so it doesn't crowd
     out the higher-signal fields at the model's input truncation point
     (embedding models have input token limits too)

Why OpenAI's text-embedding-3-small: it's inexpensive, has a generous
8191-token input limit (comfortably covers all but the most enormous
functions), and produces 1536-dim vectors by default (configurable down
via the `dimensions` param if you want to trade quality for storage/speed
later — don't bother tuning that until you have a reason to).
"""

import hashlib
import math
from dataclasses import dataclass

from openai import APIConnectionError, OpenAI, RateLimitError
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config import settings
from app.llm_client import get_embedding_model_and_dim, get_openai_client
from app.metrics import record_usage
from app.models import File, Symbol

EMBEDDING_MODEL, EMBEDDING_DIMENSIONS = get_embedding_model_and_dim()
_client = get_openai_client()


@dataclass
class EmbeddingInput:
    symbol_id: int
    text: str


def build_embedding_text(symbol: Symbol, file: File) -> str:
    """
    Constructs the composite string described in the module docstring.
    This is a genuine design decision you should feel free to iterate on
    — there is no single "correct" format. What matters is that you
    change ONE thing at a time and actually compare retrieval quality
    before/after (Week 2's manual verification step), rather than
    guessing at improvements.
    """
    parts = [f"File: {file.path}"]

    if symbol.parent_class:
        parts.append(f"Class: {symbol.parent_class}")

    if symbol.signature:
        parts.append(f"Signature: {symbol.signature}")

    if symbol.docstring:
        parts.append(f"Docstring: {symbol.docstring}")

    parts.append(f"Code:\n{symbol.source_code}")

    return "\n".join(parts)


def _deterministic_mock_embedding(text: str, dim: int = EMBEDDING_DIMENSIONS) -> list[float]:
    """Generates a normalized deterministic embedding vector from text for free/offline testing."""
    h = hashlib.sha256(text.encode("utf-8")).digest()
    vec = [((h[i % len(h)] + (i * 17) % 256) / 255.0) - 0.5 for i in range(dim)]
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


# Retry policy: embedding API calls can transiently fail on rate limits
# or connection blips, especially when you're embedding hundreds of
# symbols in a batch loop. Exponential backoff with a small number of
# attempts is standard practice — this is NOT masking a real bug, it's
# handling an expected characteristic of calling any external API at
# volume.
@retry(
    retry=retry_if_exception_type((RateLimitError, APIConnectionError)),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    stop=stop_after_attempt(5),
)
def _embed_batch_raw(texts: list[str]) -> list[list[float]]:
    if settings.use_mock_providers or settings.openai_api_key in ("mock", "test", "mock-openai-key"):
        return [_deterministic_mock_embedding(t) for t in texts]

    response = _client.embeddings.create(
        model=EMBEDDING_MODEL,
        input=texts,
    )
    # response.data is returned in the SAME ORDER as the input list —
    # this ordering guarantee is part of the OpenAI API contract and is
    # what lets us zip inputs back to outputs safely below.
    if hasattr(response, "usage") and response.usage:
        record_usage("embedding", response.usage.total_tokens)
    return [item.embedding for item in response.data]


def embed_symbols(inputs: list[EmbeddingInput], batch_size: int = 100) -> dict[int, list[float]]:
    """
    Embeds a list of symbols in batches, returning a dict mapping
    symbol_id -> vector.

    Why batch instead of one API call per symbol: each HTTP round-trip
    has fixed latency overhead independent of payload size. Batching 100
    texts into one request is dramatically faster in wall-clock time than
    100 sequential single-text requests, and it's also cheaper on
    per-request overhead. 100 is a reasonable default batch size — large
    enough to amortize latency, small enough that one failed batch
    doesn't waste an enormous amount of retry work.
    """
    results: dict[int, list[float]] = {}

    for i in range(0, len(inputs), batch_size):
        batch = inputs[i : i + batch_size]
        texts = [item.text for item in batch]
        vectors = _embed_batch_raw(texts)

        for item, vector in zip(batch, vectors):
            results[item.symbol_id] = vector

    return results
