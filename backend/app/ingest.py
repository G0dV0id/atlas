"""
Repository ingestion: clone a GitHub repo and produce a filtered list of
source files worth parsing.

Theory recap (Section 1.3 / Week 1 Phase 1):
Before we can build an AST for anything, we need to decide WHICH files are
worth parsing at all. A typical repo is mostly noise from our perspective:
dependency trees (node_modules), build artifacts, binaries, lockfiles,
vendored code. Parsing these wastes time and — worse — pollutes your
retrieval index with irrelevant chunks (e.g. a minified vendor JS file
would produce garbage "symbols" that could get retrieved for unrelated
queries). Filtering aggressively here pays off at every later stage.
"""

import os
import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import git  # GitPython

# Directories we never want to walk into at all — pruning these early
# means we don't even pay the cost of os.walk descending into them.
IGNORED_DIR_NAMES = {
    "node_modules",
    ".git",
    "dist",
    "build",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    ".next",
    "target",
    "vendor",
    ".pytest_cache",
    ".mypy_cache",
    "coverage",
    ".idea",
    ".vscode",
    "egg-info",
}

# Extension -> language. This is also how we decide whether a file is
# "parseable" at all — anything not in this map gets skipped.
EXTENSION_LANGUAGE_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
}

# Hard cap on individual file size (bytes) before we skip it. A 5MB
# "source" file is almost always generated/vendored/minified, not
# hand-written code worth indexing. Adjust if you hit real exceptions.
MAX_FILE_SIZE_BYTES = 500_000


@dataclass
class DiscoveredFile:
    absolute_path: Path
    relative_path: str  # relative to repo root — this is what we store in DB
    language: str


def clone_repo(github_url: str, dest_dir: str) -> str:
    """
    Clones the repo with depth=1 (shallow clone).

    Why depth=1: we only need the current state of the code to parse and
    embed it — we're not doing history analysis. A shallow clone is
    dramatically faster and smaller for large repos, and it's the correct
    default until you have a concrete feature that needs commit history
    (e.g. "show me how this function has evolved" — a legitimate future
    feature, but not a month-one one).

    Returns the HEAD commit SHA of the cloned repo.
    """
    if os.path.exists(dest_dir):
        shutil.rmtree(dest_dir)

    repo = git.Repo.clone_from(github_url, dest_dir, depth=1)
    return repo.head.commit.hexsha


def discover_source_files(repo_root: str) -> Iterator[DiscoveredFile]:
    """
    Walks the cloned repo and yields every file we consider worth parsing.

    This is a generator, not a list, deliberately: for large repos you
    don't want to hold every path in memory before you start processing.
    It also means the caller (ingest pipeline) can start parsing file 1
    while file 5000 hasn't been discovered yet, if you later parallelize.
    """
    root = Path(repo_root)

    for dirpath, dirnames, filenames in os.walk(root):
        # Prune ignored directories IN PLACE — this is the standard
        # os.walk trick. Modifying dirnames while iterating tells os.walk
        # not to descend into the removed entries at all, which is much
        # cheaper than walking into node_modules and then discarding
        # every file found inside it.
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIR_NAMES]

        for filename in filenames:
            ext = Path(filename).suffix
            language = EXTENSION_LANGUAGE_MAP.get(ext)
            if language is None:
                continue  # not a language we parse — skip silently

            abs_path = Path(dirpath) / filename

            try:
                size = abs_path.stat().st_size
            except OSError:
                continue  # broken symlink or similar — skip

            if size == 0 or size > MAX_FILE_SIZE_BYTES:
                continue

            # Heuristic: skip files that are almost certainly generated.
            # This is intentionally simple — a substring check — because
            # a more "correct" detector (e.g. checking for a
            # `.gitattributes` linguist-generated marker) is more
            # engineering than the problem currently warrants.
            lower_name = filename.lower()
            if any(marker in lower_name for marker in (".min.", ".bundle.", ".generated.")):
                continue

            yield DiscoveredFile(
                absolute_path=abs_path,
                relative_path=str(abs_path.relative_to(root)),
                language=language,
            )


def read_file_safely(path: Path) -> str | None:
    """
    Reads file content as UTF-8, returning None if it's not valid text.

    Why this check matters: our extension-based filter (EXTENSION_LANGUAGE_MAP)
    can still admit a file that LOOKS like source (.py extension) but is
    actually corrupted or contains binary data — rare, but it happens with
    generated files or mis-tagged extensions. Better to skip cleanly than
    to crash the whole ingestion pipeline on one bad file.
    """
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None
