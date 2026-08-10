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
from sqlalchemy.orm import Session

from app.config import settings
from app.models import File, Symbol

_client = None
if settings.anthropic_api_key:
    _client = Anthropic(api_key=settings.anthropic_api_key)

SUMMARY_MODEL = "claude-sonnet-4-6"

# Cap on how many symbol signatures we'll send for one folder summary.
# Large enough for a genuinely large module, small enough to keep the
# prompt (and cost) bounded. If a folder exceeds this, we sample rather
# than silently truncating to the first N — see _select_symbols_for_summary.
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
    # Simple even-stride sampling across the sorted list, rather than
    # just taking the first N — this avoids a bias toward whichever file
    # happens to sort first alphabetically dominating the summary.
    stride = len(rows) / MAX_SYMBOLS_PER_SUMMARY
    indices = [int(i * stride) for i in range(MAX_SYMBOLS_PER_SUMMARY)]
    return [rows[i] for i in indices]


def _build_folder_prompt(folder_path: str, rows: list[tuple[Symbol, File]]) -> str:
    by_file: dict[str, list[Symbol]] = defaultdict(list)
    for symbol, file in rows:
        by_file[file.path].append(symbol)

    blocks = []
    for file_path, symbols in sorted(by_file.items()):
        lines = [f"### {file_path}"]
        for s in symbols:
            entry = f"- {s.symbol_type} `{s.name}`"
            if s.signature:
                entry += f": {s.signature}"
            if s.docstring:
                # keep docstrings short in this context — full docstring
                # text isn't needed for a folder-level summary and just
                # inflates token cost
                short_doc = s.docstring.strip().split("\n")[0][:120]
                entry += f" — {short_doc}"
            lines.append(entry)
        blocks.append("\n".join(lines))

    return f"Folder: {folder_path}\n\n" + "\n\n".join(blocks)


def summarize_folder(db: Session, repo_id: int, folder_path: str) -> FolderSummary:
    """
    folder_path should be a prefix matched against File.path, e.g.
    "src/auth" matches "src/auth/login.py" and "src/auth/tokens.py" but
    not "src/authorization/other.py" — we match on a path-segment
    boundary (folder_path + "/") specifically to avoid that kind of
    accidental prefix collision.
    """
    if _client is None:
        raise ValueError("Anthropic API key not configured — summarization requires ANTHROPIC_API_KEY")
        
    prefix = folder_path.rstrip("/") + "/"

    all_rows = (
        db.query(Symbol, File)
        .join(File, Symbol.file_id == File.id)
        .filter(File.repo_id == repo_id)
        .all()
    )
    matching_rows = [(s, f) for s, f in all_rows if f.path.startswith(prefix)]

    if not matching_rows:
        return FolderSummary(
            folder_path=folder_path,
            summary_text="No symbols found under this folder path.",
            files_covered=0,
            symbols_covered=0,
            truncated=False,
        )

    truncated = len(matching_rows) > MAX_SYMBOLS_PER_SUMMARY
    selected_rows = _select_symbols_for_summary(matching_rows)

    prompt = _build_folder_prompt(folder_path, selected_rows)

    response = _client.messages.create(
        model=SUMMARY_MODEL,
        max_tokens=512,
        system=SUMMARY_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    )

    summary_text = "".join(block.text for block in response.content if block.type == "text")

    files_covered = len({f.path for _s, f in matching_rows})

    return FolderSummary(
        folder_path=folder_path,
        summary_text=summary_text,
        files_covered=files_covered,
        symbols_covered=len(matching_rows),
        truncated=truncated,
    )
