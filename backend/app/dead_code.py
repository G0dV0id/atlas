"""
Dead code detection: cross-reference every symbol's extracted `calls`
list (from Week 1's parser.py) against the set of all known symbol names
in the repo, to flag functions/methods that appear to never be called
anywhere in the parsed codebase.

Theory recap (Section 1.9, Week 4):
This is explicitly a HEURISTIC, not a sound analysis, and the docstring
in models.py already flagged why: our `calls` data is raw extracted call
NAMES (e.g. "verify_password"), not calls RESOLVED to a specific Symbol
id. Resolving calls precisely requires understanding imports, aliasing,
and scope — a real "which function does this call actually refer to"
analysis, which is a substantially harder problem we're deliberately not
solving in month 1 (this is exactly where a knowledge-graph phase with
proper symbol resolution, e.g. via Neo4j + import tracking, would
eventually earn its complexity).

Given that constraint, our detection heuristic is NAME-BASED: a symbol is
flagged as a dead-code CANDIDATE if its name never appears in ANY other
symbol's `calls` list, anywhere in the repo. This produces real, useful
signal, but has known false-positive sources you should present to users
honestly (see `known_limitations` on DeadCodeReport):

  - Entry points (e.g. `main`, route handler functions decorated with
    `@app.route`, test functions like `test_*` invoked by a test runner
    via reflection, not a direct call) are never "called" in the
    grep-and-cross-reference sense, but are NOT dead code.
  - Methods invoked via dynamic dispatch, interfaces, or duck typing
    (e.g. `obj.handle()` where `obj` could be one of several classes)
    won't be name-matched correctly if the call site uses a different
    variable name than the class.
  - Methods called only from OUTSIDE the ingested repo (e.g. a library
    consumed by other projects) will incorrectly show as unused.

This is why Week 4 build plan explicitly calls this a "report," not a
blocking error — surfaced as candidates for a human to review, not
ground truth.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models import File, Symbol

# Name patterns that are conventionally entry points / framework hooks
# and should NOT be flagged even if never explicitly called in-repo.
# This list is intentionally short and specific rather than trying to be
# exhaustive — extend it as you observe false positives in real repos
# you test against, rather than guessing preemptively.
_CONVENTIONAL_ENTRY_POINT_NAMES = {
    "main",
    "__init__",
    "__new__",
    "__call__",
    "__enter__",
    "__exit__",
    "__str__",
    "__repr__",
    "__eq__",
    "__hash__",
    "__len__",
    "__iter__",
    "setup",
    "teardown",
    "setUp",
    "tearDown",
}


def _is_conventional_entry_point(symbol: Symbol) -> bool:
    if symbol.name in _CONVENTIONAL_ENTRY_POINT_NAMES:
        return True
    if symbol.name.startswith("test_") or symbol.name.startswith("Test"):
        return True
    if symbol.name.startswith("__") and symbol.name.endswith("__"):
        return True
    return False


@dataclass
class DeadCodeCandidate:
    symbol_id: int
    symbol_type: str
    name: str
    parent_class: str | None
    file_path: str
    start_line: int
    end_line: int


@dataclass
class DeadCodeReport:
    candidates: list[DeadCodeCandidate]
    total_symbols_analyzed: int
    known_limitations: str = (
        "This is a name-based heuristic, not a sound analysis. False "
        "positives are expected for: framework entry points invoked by "
        "the framework rather than direct calls (e.g. route handlers, "
        "test functions), methods invoked via dynamic dispatch, and code "
        "called only from outside this repo. Review candidates manually "
        "before removing anything."
    )


def find_dead_code_candidates(db: Session, repo_id: int) -> DeadCodeReport:
    rows = db.query(Symbol, File).join(File, Symbol.file_id == File.id).filter(File.repo_id == repo_id).all()

    # Build the set of all "called names" across the entire repo. We
    # extract just the LAST segment of a dotted call (e.g.
    # "obj.get_user" -> "get_user") because our call extraction (Week 1)
    # stores the call expression as written at the call site, which may
    # be qualified with a variable name that has nothing to do with the
    # defining class name — matching on the final segment is a looser
    # but more forgiving heuristic given we're not doing real symbol
    # resolution.
    called_names: set[str] = set()
    for symbol, _file in rows:
        for call_expr in symbol.calls:
            last_segment = call_expr.rsplit(".", 1)[-1]
            called_names.add(last_segment)

    candidates: list[DeadCodeCandidate] = []
    for symbol, file in rows:
        if symbol.symbol_type == "class":
            continue  # classes aren't "called" the way functions are — skip
        if _is_conventional_entry_point(symbol):
            continue
        if symbol.name in called_names:
            continue  # found at least one call site referencing this name

        candidates.append(
            DeadCodeCandidate(
                symbol_id=symbol.id,
                symbol_type=symbol.symbol_type,
                name=symbol.name,
                parent_class=symbol.parent_class,
                file_path=file.path,
                start_line=symbol.start_line,
                end_line=symbol.end_line,
            )
        )

    return DeadCodeReport(
        candidates=candidates,
        total_symbols_analyzed=len(rows),
    )
