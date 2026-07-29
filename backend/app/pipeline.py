"""
Orchestrates the full Week 1 pipeline for a single repo:

    clone_repo()            (ingest.py)
        -> discover_source_files()   (ingest.py)
            -> for each file: read + extract_symbols()   (parser.py)
                -> persist File + Symbol rows   (models.py)

This module is intentionally synchronous and sequential for Week 1. Once
this works correctly and you understand where the time actually goes
(cloning vs parsing — profile it, don't guess), Week 4 or a later
iteration is the right time to consider parallelizing file parsing with a
process pool. Parallelizing before you've profiled is a classic case of
optimizing a part of the pipeline that might not even be the bottleneck.
"""

import logging
import os
import shutil

from sqlalchemy.orm import Session

from app.config import settings
from app.ingest import clone_repo, discover_source_files, read_file_safely
from app.models import File, Repo, Symbol
from app.parser import extract_symbols

logger = logging.getLogger("atlas.pipeline")

CLONE_ROOT = settings.atlas_clone_root


def ingest_repository(db: Session, repo_id: int, github_url: str) -> None:
    """
    Runs the full ingest+parse pipeline for one Repo row, updating its
    `status` field as it progresses. This function is designed to be
    called from a background task (see api.py) since cloning + parsing
    a real repo can take anywhere from seconds to minutes — far too long
    to hold an HTTP request open synchronously.
    """
    repo = db.get(Repo, repo_id)
    if repo is None:
        logger.error(f"ingest_repository called with unknown repo_id={repo_id}")
        return

    clone_dir = os.path.join(CLONE_ROOT, str(repo_id))

    try:
        repo.status = "cloning"  # type: ignore[assignment]
        db.commit()

        commit_sha = clone_repo(github_url, clone_dir)
        repo.commit_sha = commit_sha  # type: ignore[assignment]
        repo.clone_path = clone_dir  # type: ignore[assignment]
        repo.status = "parsing"  # type: ignore[assignment]
        db.commit()

        files_parsed = 0
        symbols_extracted = 0

        for discovered in discover_source_files(clone_dir):
            content = read_file_safely(discovered.absolute_path)
            if content is None:
                continue  # unreadable/binary — already logged as skip in ingest.py's caller if desired

            file_row = File(
                repo_id=repo.id,
                path=discovered.relative_path,
                language=discovered.language,
                content=content,
            )
            db.add(file_row)
            db.flush()  # assigns file_row.id without committing the transaction

            try:
                extracted = extract_symbols(content, discovered.language)
            except Exception:
                # A single malformed file should not kill the whole
                # ingestion run. Tree-sitter is error-tolerant at the
                # parse level, but our extraction code could still hit
                # an edge case on unusual syntax — log and continue.
                logger.exception(f"Failed to extract symbols from {discovered.relative_path}")
                continue

            for sym in extracted:
                db.add(Symbol(
                    file_id=file_row.id,
                    symbol_type=sym.symbol_type,
                    name=sym.name,
                    parent_class=sym.parent_class,
                    start_line=sym.start_line,
                    end_line=sym.end_line,
                    signature=sym.signature,
                    docstring=sym.docstring,
                    source_code=sym.source_code,
                    calls=sym.calls,
                ))
                symbols_extracted += 1

            files_parsed += 1

            # Commit periodically rather than once at the very end. For a
            # large repo, holding thousands of INSERTs in one uncommitted
            # transaction risks a very large rollback on failure, and
            # gives you zero visibility into progress from another
            # session querying the DB mid-run.
            if files_parsed % 50 == 0:
                db.commit()
                logger.info(f"repo={repo_id} progress: {files_parsed} files, {symbols_extracted} symbols")

        db.commit()
        repo.status = "ready"  # type: ignore[assignment]
        db.commit()
        logger.info(f"repo={repo_id} ingestion complete: {files_parsed} files, {symbols_extracted} symbols")

    except Exception:
        logger.exception(f"Ingestion failed for repo_id={repo_id}")
        repo.status = "failed"  # type: ignore[assignment]
        db.commit()
        raise
    finally:
        # Clean up the clone from disk once parsing is done — we've
        # already persisted file content into Postgres (models.py
        # File.content), so we don't need the working tree anymore.
        # Comment this out during development if you want to inspect
        # the clone manually.
        if os.path.exists(clone_dir):
            shutil.rmtree(clone_dir, ignore_errors=True)
