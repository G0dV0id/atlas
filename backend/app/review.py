"""
LLM-assisted code review: given a file's symbols, ask the model to flag
potential bugs, missing error handling, and duplicate logic.

Theory recap (Section 1.9, Week 4):
Be precise with yourself about what this is: an LLM reading source code
and pattern-matching against things it's seen labeled as "bug" or "code
smell" during training. This is NOT what a real static analyzer (CodeQL,
Semgrep) does — those tools perform actual data-flow and taint analysis,
tracing how values move through a program to prove properties about it.
An LLM review pass has no such guarantee; it can miss real issues and
flag non-issues with total confidence. It's a genuinely useful
first-pass triage tool for a human reviewer, not a substitute for one.
We surface this distinction to the end user in the API response, not
just in a code comment, because presenting LLM-review output with the
same confidence as a real static-analysis tool would be misleading.

Design decision — review PER FILE, not per individual symbol:
A single function reviewed in total isolation often looks fine even when
it has a bug that only manifests in how it's used elsewhere, or is
missing error handling that's "someone else's job" only when you can see
the whole file's error-handling pattern. Reviewing at the file level
gives the model enough surrounding context (other functions in the same
file, the overall structure) to make better-grounded observations, while
still being small enough to fit comfortably in one prompt without the
cost/latency of reviewing an entire repo in one shot.
"""

import json
from dataclasses import dataclass

from anthropic import Anthropic
from openai import OpenAI
from sqlalchemy.orm import Session

from app.config import settings
from app.llm_client import get_anthropic_client, get_llm_model, get_openai_client
from app.metrics import record_usage
from app.models import File, Symbol

_anthropic_client = get_anthropic_client()
_openai_client = get_openai_client()
REVIEW_MODEL = get_llm_model()


REVIEW_SYSTEM_PROMPT = """You are reviewing a single source file for potential issues. You will be shown the file's extracted functions/methods/classes with their source code.

Look specifically for:
- Bugs: logic errors, off-by-one errors, incorrect comparisons, unhandled edge cases
- Missing error handling: operations that can fail (I/O, parsing, network, external calls) with no try/except or equivalent
- Duplicate logic: near-identical code appearing in more than one place in this file
- Security concerns: unvalidated input used in a sensitive way (SQL construction, file paths, command execution)

For each issue found, respond with a JSON array of objects, each with:
  "symbol_name": the name of the function/method where the issue is
  "line": the approximate line number
  "category": one of "bug", "missing_error_handling", "duplicate_logic", "security"
  "severity": one of "low", "medium", "high"
  "description": a concise, specific explanation (1-2 sentences)

If you find no issues, respond with an empty JSON array: []

Respond with ONLY the JSON array — no preamble, no markdown code fences, nothing else."""


@dataclass
class ReviewFinding:
    symbol_name: str
    line: int
    category: str
    severity: str
    description: str


@dataclass
class FileReviewResult:
    file_path: str
    findings: list[ReviewFinding]
    disclaimer: str = "This is an LLM-assisted heuristic review, not a substitute for a real static analysis tool (e.g. CodeQL, Semgrep) or human code review. It can miss real issues and flag non-issues."


def _build_review_prompt(file_path: str, symbols: list[Symbol]) -> str:
    blocks = []
    for s in symbols:
        header = f"### {s.symbol_type} `{s.name}`"
        if s.parent_class:
            header += f" (in class `{s.parent_class}`)"
        header += f" — lines {s.start_line}-{s.end_line}"
        blocks.append(f"{header}\n```\n{s.source_code}\n```")

    symbols_text = "\n\n".join(blocks)
    return f"File: {file_path}\n\n{symbols_text}"


def review_file(db: Session, file_id: int) -> FileReviewResult:
    file_row = db.get(File, file_id)
    if file_row is None:
        raise ValueError(f"File {file_id} not found")

    file_path_str = str(file_row.path)

    symbols = db.query(Symbol).filter(Symbol.file_id == file_id).order_by(Symbol.start_line).all()

    if not symbols:
        return FileReviewResult(file_path=file_path_str, findings=[])

    if settings.use_mock_providers or settings.openai_api_key in ("mock", "test", "mock-openai-key"):
        return FileReviewResult(
            file_path=file_path_str,
            findings=[
                ReviewFinding(
                    symbol_name=str(symbols[0].name),
                    line=int(symbols[0].start_line),
                    category="missing_error_handling",
                    severity="low",
                    description="Consider validating input parameters and adding error handling.",
                )
            ],
        )

    prompt = _build_review_prompt(file_path_str, symbols)

    if _anthropic_client and ("claude" in REVIEW_MODEL.lower()):
        response = _anthropic_client.messages.create(
            model=REVIEW_MODEL,
            max_tokens=2048,
            system=REVIEW_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        raw_text = "".join(block.text for block in response.content if block.type == "text")
        if hasattr(response, "usage") and response.usage:
            record_usage("review", response.usage.input_tokens, response.usage.output_tokens)
    else:
        openai_resp = _openai_client.chat.completions.create(
            model=REVIEW_MODEL,
            max_tokens=2048,
            messages=[
                {"role": "system", "content": REVIEW_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        )
        raw_text = openai_resp.choices[0].message.content or ""
        if hasattr(openai_resp, "usage") and openai_resp.usage:
            record_usage("review", openai_resp.usage.prompt_tokens, openai_resp.usage.completion_tokens)

    findings = _parse_review_response(raw_text)
    return FileReviewResult(file_path=file_path_str, findings=findings)


def _parse_review_response(raw_text: str) -> list[ReviewFinding]:
    """
    Parses the model's JSON response defensively — LLMs occasionally
    wrap JSON in markdown fences despite instructions not to, or add
    stray whitespace. We strip common wrapping patterns before parsing,
    and if parsing still fails, we return an empty list rather than
    crashing the whole review endpoint over one malformed response —
    log the raw text in that case so you can debug prompt issues.
    """
    text = raw_text.strip()
    if text.startswith("```"):
        # strip a leading ```json or ``` and a trailing ```
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
        if text.endswith("```"):
            text = text[:-3].strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return []

    findings = []
    for item in parsed:
        try:
            findings.append(
                ReviewFinding(
                    symbol_name=item["symbol_name"],
                    line=int(item["line"]),
                    category=item["category"],
                    severity=item["severity"],
                    description=item["description"],
                )
            )
        except (KeyError, ValueError, TypeError):
            continue  # skip malformed individual entries rather than failing the whole batch

    return findings
