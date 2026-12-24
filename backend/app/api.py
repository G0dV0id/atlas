"""
Atlas API — production entrypoint.

Design notes carried forward from Weeks 1-4 (see individual modules for
the deep theory):

  - Ingestion and embedding run as FastAPI BackgroundTasks, not a real
    task queue. This is a known, intentional scope boundary — see
    "Known limitations" in the README before scaling this beyond solo/
    small-team use. BackgroundTasks runs in-process and does not survive
    a server restart or scale across multiple worker processes.
  - Every long-running operation exposes a `status` field on the Repo
    row that the frontend polls, rather than the API holding a request
    open or using websockets. Simpler to reason about and debug for a
    solo build; revisit if you need push-based progress updates later.

Production additions in this file specifically:
  - CORS middleware, configured via an environment variable
    (ATLAS_CORS_ORIGINS) rather than hardcoded, so the same backend
    image can serve a locally-run frontend (http://localhost:5173) or a
    deployed one without a code change.
  - GET /health — a dependency-free liveness check for container
    orchestration (Docker healthcheck, load balancer, etc.) that does
    NOT touch the database, so it can distinguish "process is up" from
    "process is up but DB is unreachable" if you later add a readiness
    check alongside it.
  - GET /repos — lists all repos, needed for the dashboard's repo list
    view (Weeks 1-4 only ever operated on a single already-known
    repo_id).
  - GET /repos/{id}/files — a lightweight file listing (no content, no
    symbols) for the frontend's "pick a file to review" selector.
  - GET /repos/{id}/folders — distinct top-level folder paths derived
    from ingested file paths, for the frontend's folder-summary
    selector.
  - DELETE /repos/{id} — removes a repo's Postgres rows (cascade via
    the ORM relationship) and its Qdrant collection, so the dashboard
    can offer real repo management, not just accumulate repos forever.
"""

from contextlib import asynccontextmanager

import logging

from fastapi import BackgroundTasks, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, HttpUrl
from sqlalchemy.orm import Session

from app.api_models import PaginatedResponse
from app.ask import ask
from app.auth import require_api_key
from app.config import settings
from app.cost_tracker import estimate_costs
from app.db import get_db, init_db
from app.dead_code import find_dead_code_candidates
from app.embed_pipeline import embed_repository
from app.errors import AtlasError, NotFoundError, StateConflictError
from app.health import router as health_router
from app.hybrid_search import invalidate_bm25_cache
from app.logging_config import setup_logging
from app.metrics import get_metrics
from app.middleware.error_handler import atlas_error_handler
from app.middleware.request_id import RequestIDMiddleware
from app.middleware.timing import TimingMiddleware
from app.models import File, Repo, Symbol
from app.pagination import PaginatedParams, get_pagination_params, paginate_query
from app.pipeline import ingest_repository
from app.query import retrieve
from app.rate_limiter import query_rate_limiter
from app.reingestion import reingest_repo
from app.review import review_file
from app.summarize import summarize_folder
from app.symbol_graph import get_callees, get_callers
from app.vectorstore import delete_repo_collection

setup_logging()

logger = logging.getLogger("atlas.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Atlas API",
    description="AI-powered codebase Q&A with citation-grounded answers.",
    version="1.0.0",
    dependencies=[Depends(require_api_key)],
    lifespan=lifespan,
)

# CORS: configured via env var so the same image works for local dev
# (frontend on :5173) and a real deployment without rebuilding. A
# comma-separated list, e.g. "http://localhost:5173,https://atlas.example.com".
_cors_origins = settings.cors_origins_list

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(TimingMiddleware)
app.add_middleware(RequestIDMiddleware)

app.add_exception_handler(AtlasError, atlas_error_handler)
app.include_router(health_router)


# --- Request/response schemas -------------------------------------------


class CreateRepoRequest(BaseModel):
    github_url: HttpUrl


class RepoResponse(BaseModel):
    id: int
    url: str
    status: str
    commit_sha: str | None

    class Config:
        from_attributes = True


class SymbolResponse(BaseModel):
    id: int
    symbol_type: str
    name: str
    parent_class: str | None
    start_line: int
    end_line: int
    signature: str | None
    docstring: str | None
    calls: list

    class Config:
        from_attributes = True


class FileSummaryResponse(BaseModel):
    id: int
    path: str
    language: str

    class Config:
        from_attributes = True


# =========================================================================
# WEEK 1 — repo management + ingestion + parsing
# =========================================================================


@app.post("/repos", response_model=RepoResponse, status_code=202)
def create_repo(
    payload: CreateRepoRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Registers a repo and kicks off ingestion in the background. Returns
    immediately with status="pending" — the frontend polls GET
    /repos/{id} to track progress through cloning -> parsing -> ready.
    """
    url_str = str(payload.github_url)

    existing = db.query(Repo).filter(Repo.url == url_str).first()
    if existing is not None:
        return existing

    repo = Repo(url=url_str, clone_path="", status="pending")
    db.add(repo)
    db.commit()
    db.refresh(repo)

    if settings.use_celery:
        try:
            from app.tasks import ingest_repository_celery

            ingest_repository_celery.delay(repo.id, url_str)
        except Exception as e:
            logger.warning(f"Celery dispatch failed ({e}), falling back to BackgroundTasks")
            background_tasks.add_task(ingest_repository, repo.id, url_str)
    else:
        background_tasks.add_task(ingest_repository, repo.id, url_str)

    return repo


@app.get("/repos", response_model=list[RepoResponse])
def list_repos(db: Session = Depends(get_db)):
    """Lists every ingested repo, most recently created first — powers
    the dashboard's repo list view."""
    return db.query(Repo).order_by(Repo.created_at.desc()).all()


@app.get("/repos/{repo_id}", response_model=RepoResponse)
def get_repo(repo_id: int, db: Session = Depends(get_db)):
    repo = db.get(Repo, repo_id)
    if repo is None:
        raise NotFoundError("Repo not found")
    return repo


@app.delete("/repos/{repo_id}", status_code=204)
def delete_repo(repo_id: int, db: Session = Depends(get_db)):
    """
    Removes a repo entirely: Postgres rows (Files and Symbols cascade
    via the ORM relationship configured in models.py) and its Qdrant
    collection. Also invalidates the in-process BM25 cache for this
    repo_id so a stale index can't be queried after deletion.
    """
    repo = db.get(Repo, repo_id)
    if repo is None:
        raise NotFoundError("Repo not found")

    db.delete(repo)
    db.commit()

    delete_repo_collection(repo_id)
    invalidate_bm25_cache(repo_id)


@app.post("/repos/{repo_id}/reingest", response_model=RepoResponse, status_code=202)
def reingest_repo_endpoint(
    repo_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Clears existing data for the repo and kicks off re-ingestion.
    """
    return reingest_repo(db, repo_id, background_tasks)


@app.get("/repos/{repo_id}/symbols", response_model=PaginatedResponse[SymbolResponse])
def list_repo_symbols(
    repo_id: int,
    symbol_type: str | None = None,
    pagination: PaginatedParams = Depends(get_pagination_params),
    db: Session = Depends(get_db),
):
    repo = db.get(Repo, repo_id)
    if repo is None:
        raise NotFoundError("Repo not found")

    query = db.query(Symbol).join(File, Symbol.file_id == File.id).filter(File.repo_id == repo_id)
    if symbol_type is not None:
        query = query.filter(Symbol.symbol_type == symbol_type)

    query = query.order_by(Symbol.file_id, Symbol.start_line)
    items, total = paginate_query(query, pagination)

    return PaginatedResponse(items=[SymbolResponse.model_validate(s) for s in items], total=total, page=pagination.page, page_size=pagination.page_size)


@app.get("/repos/{repo_id}/symbols/{symbol_id}/callers", response_model=list[SymbolResponse])
def get_symbol_callers(repo_id: int, symbol_id: int, db: Session = Depends(get_db)):
    repo = db.get(Repo, repo_id)
    if repo is None:
        raise NotFoundError("Repo not found")
    symbols = get_callers(db, repo_id, symbol_id)
    return symbols


@app.get("/repos/{repo_id}/symbols/{symbol_id}/callees", response_model=list[SymbolResponse])
def get_symbol_callees(repo_id: int, symbol_id: int, db: Session = Depends(get_db)):
    repo = db.get(Repo, repo_id)
    if repo is None:
        raise NotFoundError("Repo not found")
    symbols = get_callees(db, repo_id, symbol_id)
    return symbols


@app.get("/repos/{repo_id}/files", response_model=list[FileSummaryResponse])
def list_repo_files(repo_id: int, db: Session = Depends(get_db)):
    """Lightweight file listing (no content, no symbols) — powers the
    frontend's file picker for the Week 4 review feature."""
    repo = db.get(Repo, repo_id)
    if repo is None:
        raise NotFoundError("Repo not found")

    return db.query(File).filter(File.repo_id == repo_id).order_by(File.path).all()


@app.get("/repos/{repo_id}/folders")
def list_repo_folders(repo_id: int, db: Session = Depends(get_db)):
    """
    Derives the distinct top-level folder paths from ingested file
    paths — e.g. "src/flask/cli.py" contributes "src" and "src/flask".
    Powers the frontend's folder-summary selector. This is computed
    on-the-fly from File.path rather than stored as its own table,
    since it's cheap to derive and keeps us from needing to keep a
    separate folder table in sync with file ingestion.
    """
    repo = db.get(Repo, repo_id)
    if repo is None:
        raise NotFoundError("Repo not found")

    paths = [row[0] for row in db.query(File.path).filter(File.repo_id == repo_id).all()]

    folders: set[str] = set()
    for path in paths:
        parts = path.split("/")[:-1]  # drop the filename
        accumulated = ""
        for part in parts:
            accumulated = f"{accumulated}/{part}" if accumulated else part
            folders.add(accumulated)

    return {"folders": sorted(folders)}


@app.get("/repos/{repo_id}/files/{file_id}", response_model=dict)
def get_file_detail(repo_id: int, file_id: int, db: Session = Depends(get_db)):
    file_row = db.get(File, file_id)
    if file_row is None or file_row.repo_id != repo_id:
        raise NotFoundError("File not found")

    symbols = db.query(Symbol).filter(Symbol.file_id == file_id).order_by(Symbol.start_line).all()

    return {
        "path": file_row.path,
        "language": file_row.language,
        "content": file_row.content,
        "symbols": [SymbolResponse.model_validate(s).model_dump() for s in symbols],
    }


# =========================================================================
# WEEK 2 — embedding + raw retrieval
# =========================================================================


@app.post("/repos/{repo_id}/embed", status_code=202)
def trigger_embedding(
    repo_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    repo = db.get(Repo, repo_id)
    if repo is None:
        raise NotFoundError("Repo not found")
    if repo.status != "ready":
        raise StateConflictError(f"Repo must be in 'ready' status to embed (currently: {repo.status})")

    if settings.use_celery:
        try:
            from app.tasks import embed_repository_celery

            embed_repository_celery.delay(repo_id)
        except Exception as e:
            logger.warning(f"Celery dispatch failed ({e}), falling back to BackgroundTasks")
            background_tasks.add_task(embed_repository, repo_id)
    else:
        background_tasks.add_task(embed_repository, repo_id)
    return {"repo_id": repo_id, "status": "embedding_started"}


class QueryRequest(BaseModel):
    question: str
    top_k: int = 10


@app.post("/repos/{repo_id}/query", dependencies=[Depends(query_rate_limiter)])
def query_repo(repo_id: int, payload: QueryRequest, db: Session = Depends(get_db)):
    repo = db.get(Repo, repo_id)
    if repo is None:
        raise NotFoundError("Repo not found")
    if repo.status not in ("indexed",):
        raise StateConflictError(f"Repo must be indexed before querying (currently: {repo.status})")

    results = retrieve(repo_id, payload.question, top_k=payload.top_k)
    return {"question": payload.question, "results": [r.__dict__ for r in results]}


# =========================================================================
# WEEK 3 — hybrid search + grounded generation with citations
# =========================================================================


class AskRequest(BaseModel):
    question: str
    top_k: int = 8
    conversation_id: str | None = None


@app.post("/repos/{repo_id}/ask", dependencies=[Depends(query_rate_limiter)])
def ask_repo(repo_id: int, payload: AskRequest, db: Session = Depends(get_db)):
    repo = db.get(Repo, repo_id)
    if repo is None:
        raise NotFoundError("Repo not found")
    if repo.status != "indexed":
        raise StateConflictError(f"Repo must be indexed before asking questions (currently: {repo.status})")

    result = ask(db, repo_id, payload.question, top_k=payload.top_k, conversation_id=payload.conversation_id)

    return {
        "question": result.question,
        "answer": result.answer.answer_text,
        "citations": [c.__dict__ for c in result.answer.citations],
        "unverified_citation_markers": result.answer.unverified_markers,
        "chunks_retrieved": result.chunks_retrieved,
        "conversation_id": result.conversation_id,
    }


# =========================================================================
# WEEK 4 — dead code detection, LLM review, folder summaries
# =========================================================================


@app.get("/repos/{repo_id}/dead-code")
def dead_code_report(repo_id: int, db: Session = Depends(get_db)):
    repo = db.get(Repo, repo_id)
    if repo is None:
        raise NotFoundError("Repo not found")

    report = find_dead_code_candidates(db, repo_id)
    return {
        "total_symbols_analyzed": report.total_symbols_analyzed,
        "candidates": [c.__dict__ for c in report.candidates],
        "known_limitations": report.known_limitations,
    }


@app.post("/repos/{repo_id}/files/{file_id}/review")
def review_file_endpoint(repo_id: int, file_id: int, db: Session = Depends(get_db)):
    file_row = db.get(File, file_id)
    if file_row is None or file_row.repo_id != repo_id:
        raise NotFoundError("File not found")

    result = review_file(db, file_id)
    return {
        "file_path": result.file_path,
        "findings": [f.__dict__ for f in result.findings],
        "disclaimer": result.disclaimer,
    }


class FolderSummaryRequest(BaseModel):
    folder_path: str


@app.post("/repos/{repo_id}/folders/summary")
def folder_summary_endpoint(repo_id: int, payload: FolderSummaryRequest, db: Session = Depends(get_db)):
    repo = db.get(Repo, repo_id)
    if repo is None:
        raise NotFoundError("Repo not found")

    result = summarize_folder(db, repo_id, payload.folder_path)
    return {
        "folder_path": result.folder_path,
        "summary": result.summary_text,
        "files_covered": result.files_covered,
        "symbols_covered": result.symbols_covered,
        "truncated": result.truncated,
    }


# =========================================================================
# PHASE 5 — analytics & cost tracking
# =========================================================================


@app.get("/metrics")
def metrics_endpoint():
    """Returns a snapshot of all API token usage since process start.
    Useful for monitoring costs and debugging unexpectedly high bills."""
    snapshot = get_metrics()
    return {
        "operations": [
            {
                "operation": op.operation,
                "input_tokens": op.input_tokens,
                "output_tokens": op.output_tokens,
                "total_tokens": op.total_tokens,
                "call_count": op.call_count,
            }
            for op in snapshot.operations
        ],
        "total_input_tokens": snapshot.total_input_tokens,
        "total_output_tokens": snapshot.total_output_tokens,
        "total_tokens": snapshot.total_tokens,
        "total_calls": snapshot.total_calls,
    }


@app.get("/repos/{repo_id}/costs")
def repo_costs_endpoint(repo_id: int, db: Session = Depends(get_db)):
    """Returns estimated USD costs for all API operations. Costs are
    currently global (not per-repo) since metrics are in-memory counters —
    see metrics.py for the rationale and future upgrade path."""
    repo = db.get(Repo, repo_id)
    if repo is None:
        raise NotFoundError("Repo not found")

    snapshot = get_metrics()
    estimate = estimate_costs(snapshot)
    return {
        "total_cost_usd": estimate.total_cost_usd,
        "operations": [
            {
                "operation": op.operation,
                "input_cost_usd": op.input_cost_usd,
                "output_cost_usd": op.output_cost_usd,
                "total_cost_usd": op.total_cost_usd,
                "input_tokens": op.input_tokens,
                "output_tokens": op.output_tokens,
                "call_count": op.call_count,
            }
            for op in estimate.operations
        ],
        "disclaimer": estimate.disclaimer,
    }
