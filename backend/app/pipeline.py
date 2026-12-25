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

from app.config import settings
from app.db import SessionLocal
from app.ingest import clone_repo, discover_source_files, read_file_safely
from app.models import File, Repo, Symbol
from app.parser import extract_symbols

logger = logging.getLogger("atlas.pipeline")

CLONE_ROOT = settings.atlas_clone_root


def ingest_repository(repo_id: int, github_url: str) -> None:
    """
    Runs the full ingest+parse pipeline for one Repo row, updating its
    `status` field as it progresses. This function manages its own
    SQLAlchemy session lifecycle so it is safe to run inside a FastAPI
    BackgroundTask or external worker.

    Parsing is fail-fast: a repository is only marked ready when every
    readable source file has been parsed successfully. This avoids
    silently persisting a File row with no corresponding symbols and
    reporting a misleading successful ingestion.
    """
    with SessionLocal() as db:
        repo = db.get(Repo, repo_id)
        if repo is None:
            logger.error(f"ingest_repository called with unknown repo_id={repo_id}")
            return

        os.makedirs(CLONE_ROOT, exist_ok=True)
        clone_dir = os.path.join(CLONE_ROOT, str(repo_id))

        try:
            repo.status = "cloning"
            db.commit()

            commit_sha = clone_repo(github_url, clone_dir)
            repo.commit_sha = commit_sha
            repo.clone_path = clone_dir
            repo.status = "parsing"
            db.commit()

            files_parsed = 0
            symbols_extracted = 0

            for discovered in discover_source_files(clone_dir):
                content = read_file_safely(discovered.absolute_path)
                if content is None:
                    continue  # unreadable/binary

                # Parse before persisting the File row. If parsing fails,
                # the outer handler marks the repo failed and removes any
                # rows committed by earlier batches.
                extracted = extract_symbols(content, discovered.language)

                file_row = File(
                    repo_id=repo.id,
                    path=discovered.relative_path,
                    language=discovered.language,
                    content=content,
                )
                db.add(file_row)
                db.flush()  # assigns file_row.id without committing the transaction

                for sym in extracted:
                    db.add(
                        Symbol(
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
                        )
                    )
                    symbols_extracted += 1

                files_parsed += 1

                if files_parsed % 50 == 0:
                    db.commit()
                    logger.info(f"repo={repo_id} progress: {files_parsed} files, {symbols_extracted} symbols")

            repo.status = "ready"
            db.commit()
            logger.info(f"repo={repo_id} ingestion complete: {files_parsed} files, {symbols_extracted} symbols")

        except Exception:
            logger.exception(f"Ingestion failed for repo_id={repo_id}")
            db.rollback()
            try:
                db.query(File).filter(File.repo_id == repo_id).delete(synchronize_session=False)
                failed_repo = db.get(Repo, repo_id)
                if failed_repo:
                    failed_repo.status = "failed"
                db.commit()
            except Exception:
                db.rollback()
            raise
        finally:
            if os.path.exists(clone_dir):
                shutil.rmtree(clone_dir, ignore_errors=True)
