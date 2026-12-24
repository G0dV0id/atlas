"""
Folder-level summarization: for each top-level (or specified) directory,
gather its symbols and ask the LLM to describe the folder's apparent
responsibility.

Theory recap (Section 1.9, Week 4):
This is explicitly NOT a new retrieval mechanism — it's the SAME
retrieval-then-generate pattern from Week 3, applied at a coarser grain
(a whole folder's symbols as context, instead of a hybrid-search-selected
top-K). It's a cheap, high-perceived-value feature precisely because it
reuses infrastructure you've already built and tested, rather than
requiring new machinery.

Design decision — why we send ALL symbols in a folder, not a retrieved
subset: unlike ask.py (Week 3), there's no user QUESTION to retrieve
against here — the "query" is implicitly "what is this folder for," which
isn't well served by vector/BM25 retrieval (there's no natural query
string). Instead we send every symbol's SIGNATURE + DOCSTRING (not full
source, to control token cost) for every file in the folder. For a
folder with an unreasonable number of symbols, we truncate and note the
truncation explicitly rather than silently dropping data — see
MAX_SYMBOLS_PER_SUMMARY.
"""

from collections import defaultdict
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
SUMMARY_MODEL = get_llm_model()

# Cap on how many symbol signatures we'll send for one folder summary.
MAX_SYMBOLS_PER_SUMMARY = 150

SUMMARY_SYSTEM_PROMPT = """You are summarizing what a folder in a codebase is responsible for, based on the functions, classes, and methods defined in it.

You will be given a list of files in the folder, each with its defined symbols (name, signature, and docstring where available — not full source code).

Write a concise summary (3-5 sentences) covering:
- What this folder's apparent responsibility/purpose is within the larger codebase
- The main classes or functions that seem most central to that responsibility
- Any notable pattern (e.g. "this is a data access layer", "this handles HTTP routing", "this is test code")

Be specific and grounded in what you actually see — don't guess at functionality not evidenced by the symbol names/signatures/docstrings shown."""


@dataclass
class FolderSummary:
    folder_path: str
    summary_text: str
    files_covered: int
    symbols_covered: int
    truncated: bool


def _select_symbols_for_summary(rows: list[tuple[Symbol, File]]) -> list[tuple[Symbol, File]]:
    if len(rows) <= MAX_SYMBOLS_PER_SUMMARY:
        return rows
    stride = len(rows) / MAX_SYMBOLS_PER_SUMMARY
    indices = [int(i * stride) for i in range(MAX_SYMBOLS_PER_SUMMARY)]
    return [rows[i] for i in indices]


def _build_folder_prompt(folder_path: str, rows: list[tuple[Symbol, File]]) -> str:
    by_file: dict[str, list[Symbol]] = defaultdict(list)
    for symbol, file in rows:
        by_file[str(file.path)].append(symbol)

    blocks = []
    for file_path, symbols in sorted(by_file.items()):
        lines = [f"### {file_path}"]
        for s in symbols:
            entry = f"- {s.symbol_type} `{s.name}`"
            if s.signature:
                entry += f": {s.signature}"
            if s.docstring:
                short_doc = str(s.docstring).strip().split("\n")[0][:120]
                entry += f" — {short_doc}"
            lines.append(entry)
        blocks.append("\n".join(lines))

    return f"Folder: {folder_path}\n\n" + "\n\n".join(blocks)


def summarize_folder(db: Session, repo_id: int, folder_path: str) -> FolderSummary:
    prefix = folder_path.rstrip("/") + "/"

    all_rows = db.query(Symbol, File).join(File, Symbol.file_id == File.id).filter(File.repo_id == repo_id).all()
    matching_rows = [(s, f) for s, f in all_rows if str(f.path).startswith(prefix)]

    if not matching_rows:
        return FolderSummary(
            folder_path=folder_path,
            summary_text="No symbols found under this folder path.",
            files_covered=0,
            symbols_covered=0,
            truncated=False,
        )

    files_covered = len({str(f.path) for _s, f in matching_rows})
    truncated = len(matching_rows) > MAX_SYMBOLS_PER_SUMMARY
    selected_rows = _select_symbols_for_summary(matching_rows)

    if settings.use_mock_providers or settings.openai_api_key in ("mock", "test", "mock-openai-key"):
        return FolderSummary(
            folder_path=folder_path,
            summary_text=f"The folder '{folder_path}' organizes core module logic across {files_covered} files with {len(matching_rows)} symbols.",
            files_covered=files_covered,
            symbols_covered=len(matching_rows),
            truncated=truncated,
        )

    prompt = _build_folder_prompt(folder_path, selected_rows)

    if _anthropic_client and ("claude" in SUMMARY_MODEL.lower()):
        response = _anthropic_client.messages.create(
            model=SUMMARY_MODEL,
            max_tokens=512,
            system=SUMMARY_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        summary_text = "".join(block.text for block in response.content if block.type == "text")
        if hasattr(response, "usage") and response.usage:
            record_usage("summary", response.usage.input_tokens, response.usage.output_tokens)
    else:
        openai_resp = _openai_client.chat.completions.create(
            model=SUMMARY_MODEL,
            max_tokens=512,
            messages=[
                {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        )
        summary_text = openai_resp.choices[0].message.content or ""
        if hasattr(openai_resp, "usage") and openai_resp.usage:
            record_usage("summary", openai_resp.usage.prompt_tokens, openai_resp.usage.completion_tokens)

    return FolderSummary(
        folder_path=folder_path,
        summary_text=summary_text,
        files_covered=files_covered,
        symbols_covered=len(matching_rows),
        truncated=truncated,
    )
