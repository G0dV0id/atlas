"""
Generation + citation-grounding.

Theory recap (Section 1.6-1.7, Week 3 Phase 1):
This is the step where retrieved chunks (from hybrid_search.py) become an
actual answer. The critical design decision, per Theory 1.7, is that
citations must be STRUCTURALLY VERIFIABLE, not just "the model said it
cited something." We do this by:

  1. Assigning each retrieved chunk a small integer ID ([1], [2], ...) in
     the prompt — NOT the raw symbol_id, which would leak internal DB
     details into the prompt for no benefit and could be arbitrarily
     large/unpredictable.
  2. Instructing the model to reference these bracketed IDs inline in its
     answer, e.g. "Authentication is handled by verifying credentials [2]
     against the stored hash [2][3]."
  3. After generation, we PARSE the answer text for [N] patterns with a
     regex, and cross-reference every found N against the actual set of
     IDs we sent in the prompt.
  4. Any citation the model produces that ISN'T in that set is dropped
     from the final citations list (not shown to the user as a citation)
     — this is what makes citations "verifiable" rather than "the model
     said so": we only ever surface citations we can prove point to real,
     retrieved context, never a hallucinated reference to something never
     actually shown to the model.

This is genuinely one of the more important engineering decisions in the
whole project — it's the difference between "an AI tool that seems to
cite sources" and "an AI tool whose citations you can actually trust,"
which matters enormously for a code-review/explanation tool where wrong
answers presented confidently are worse than no answer.
"""

import re
from dataclasses import dataclass

from anthropic import Anthropic
from openai import OpenAI

from app.config import settings
from app.hybrid_search import HybridResult
from app.llm_client import get_anthropic_client, get_llm_model, get_openai_client
from app.metrics import record_usage

_anthropic_client = get_anthropic_client()
_openai_client = get_openai_client()
GENERATION_MODEL = get_llm_model()

SYSTEM_PROMPT = """You are a code assistant answering questions about a specific codebase.

You will be given numbered context chunks, each containing a function or class from the codebase, along with its file path and line numbers.

Rules:
1. Answer ONLY using information present in the provided context chunks. If the context doesn't contain enough information to answer, say so explicitly — do not use outside knowledge about what a codebase "probably" does.
2. Whenever you make a claim that comes from a specific chunk, cite it inline using its bracketed number, like [1] or [2][3] for claims supported by multiple chunks.
3. Be precise about what the code actually does — don't guess at behavior you can't see in the provided context.
4. Keep your answer focused and technical. This is for a developer trying to understand the codebase, not a general audience."""


def _format_context_chunk(index: int, result: HybridResult) -> str:
    location = f"{result.file_path}:{result.start_line}-{result.end_line}"
    header = f"[{index}] {result.symbol_type} `{result.name}`"
    if result.parent_class:
        header += f" (in class `{result.parent_class}`)"
    header += f" — {location}"

    parts = [header]
    if result.signature:
        parts.append(f"Signature: {result.signature}")
    if result.docstring:
        parts.append(f"Docstring: {result.docstring}")
    parts.append(f"```\n{result.source_code}\n```")

    return "\n".join(parts)


def build_prompt(question: str, results: list[HybridResult]) -> str:
    context_blocks = [_format_context_chunk(i, r) for i, r in enumerate(results, start=1)]
    context_text = "\n\n".join(context_blocks)

    return f"""Context chunks from the codebase:

{context_text}

---

Question: {question}"""


@dataclass
class Citation:
    marker: int  # the [N] number as it appeared in the answer
    symbol_id: int
    name: str
    file_path: str
    start_line: int
    end_line: int


@dataclass
class GroundedAnswer:
    answer_text: str
    citations: list[Citation]
    # citation markers the model used that did NOT correspond to any
    # retrieved chunk — surfaced for debugging/monitoring, not shown to
    # the end user. A consistently non-empty list here across many
    # queries is a signal to tighten the system prompt.
    unverified_markers: list[int]


_CITATION_MARKER_RE = re.compile(r"\[(\d+)\]")


def generate_grounded_answer(
    question: str,
    results: list[HybridResult],
    history: list[dict] | None = None,
) -> GroundedAnswer:
    """
    Calls the LLM with retrieved context, then parses + verifies
    citations per the module docstring above.
    """
    if not results:
        return GroundedAnswer(
            answer_text="I couldn't find any relevant code for this question in the indexed repository.",
            citations=[],
            unverified_markers=[],
        )

    if settings.use_mock_providers or settings.openai_api_key in ("mock", "test", "mock-openai-key"):
        first = results[0]
        answer_text = f"Based on [{1}], the functionality for '{question}' is implemented in `{first.name}` located at `{first.file_path}` (lines {first.start_line}-{first.end_line})."
        return _parse_and_verify_citations(answer_text, results)

    prompt = build_prompt(question, results)

    messages: list[dict] = []
    if history:
        for msg in history:
            messages.append({"role": str(msg["role"]), "content": str(msg["content"])})
    messages.append({"role": "user", "content": prompt})

    if _anthropic_client and ("claude" in GENERATION_MODEL.lower()):
        response = _anthropic_client.messages.create(
            model=GENERATION_MODEL,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=messages,  # type: ignore[arg-type]
        )
        answer_text = "".join(block.text for block in response.content if block.type == "text")
        if hasattr(response, "usage") and response.usage:
            record_usage("generation", response.usage.input_tokens, response.usage.output_tokens)
    else:
        openai_messages = [{"role": "system", "content": SYSTEM_PROMPT}] + messages
        openai_resp = _openai_client.chat.completions.create(
            model=GENERATION_MODEL,
            max_tokens=1024,
            messages=openai_messages,  # type: ignore[arg-type]
        )
        answer_text = openai_resp.choices[0].message.content or ""
        if hasattr(openai_resp, "usage") and openai_resp.usage:
            record_usage("generation", openai_resp.usage.prompt_tokens, openai_resp.usage.completion_tokens)

    return _parse_and_verify_citations(answer_text, results)


def _parse_and_verify_citations(answer_text: str, results: list[HybridResult]) -> GroundedAnswer:
    # valid_ids is the set of [N] markers we ACTUALLY sent in the prompt
    # — 1-indexed, matching build_prompt's enumeration.
    valid_index_to_result = {i: r for i, r in enumerate(results, start=1)}

    found_markers = {int(m) for m in _CITATION_MARKER_RE.findall(answer_text)}

    citations: list[Citation] = []
    unverified: list[int] = []

    for marker in sorted(found_markers):
        result = valid_index_to_result.get(marker)
        if result is None:
            unverified.append(marker)
            continue
        citations.append(
            Citation(
                marker=marker,
                symbol_id=result.symbol_id,
                name=result.name,
                file_path=result.file_path,
                start_line=result.start_line,
                end_line=result.end_line,
            )
        )

    return GroundedAnswer(
        answer_text=answer_text,
        citations=citations,
        unverified_markers=unverified,
    )
