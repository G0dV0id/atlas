# Atlas Technical Review & Implementation Roadmap

---

## 1. Executive Summary

**Atlas** is an AI-powered codebase exploration and Q&A platform. Its core value proposition is indexing GitHub repositories via **Abstract Syntax Tree (AST) symbol extraction**, generating hybrid semantic/lexical search indexes (**Qdrant vectors + BM25**), and synthesizing answers via Large Language Models (**Anthropic Claude / OpenAI GPT-4o**) with **structurally verified citation markers** pointing to exact files and line ranges.

### Current Reality of the Codebase
* **High-Quality Algorithmic Foundation**: The core information retrieval concepts (Tree-sitter AST extraction across Python/JS/TS, composite embedding synthesis, BM25Okapi tokenization, Reciprocal Rank Fusion, citation marker verification) are well-architected, highly documented, and conceptually grounded.
* **Significant Operational Fragility & Broken Test Suite**: The automated test suite is currently **broken** (5 failed, 3 errors out of 8 tests in `backend/tests/test_api.py`), with only 46% test coverage and zero automated unit/integration tests for the core parsing, embedding, hybrid search, generation, and summarization pipelines.
* **Critical Runtime & Data Integrity Flaws**:
  1. **FastAPI Background Task DB Lifecycle Bug**: Request-scoped SQLAlchemy sessions (`db: Session`) are passed into background tasks (`ingest_repository`, `embed_repository`, `reingest_repo`), causing closed session crashes and race conditions upon request completion.
  2. **Database Constraint & Foreign Key Deletion Flaws**: `reingest_repo` attempts bulk deletion of `File` records (`db.query(File).filter(...).delete()`), which triggers a foreign key violation in Postgres because `Symbol.file_id` lacks database-level `ON DELETE CASCADE`. Furthermore, `Conversation` lacks cascade deletion from `Repo`.
  3. **Container Healthcheck Failure**: `docker-compose.yml` probes `GET /health`, but `app/health.py` only defines `/health/live` and `/health/ready`, causing Docker healthchecks to return 404.
  4. **Frontend-Backend Contract Inconsistencies**: The `/repos/{id}/symbols` API was updated to return a paginated envelope (`PaginatedResponse`), but the frontend UI `SymbolsPanel.jsx` does not support pagination and only displays the first 20 items.

---

## 2. Atlas Architecture Reconstruction

### Product & Domain Model
* **Target User**: Software engineers, tech leads, and codebase reviewers onboarding onto or auditing unfamiliar codebases.
* **Core Problem**: Traditional code search is either purely lexical (grep misses concepts) or ungrounded AI chat (hallucinates code). Atlas provides deterministic AST symbol-level grounding with verified citations.

```
+----------------------------------------------------------------------------------------------------+
|                                              FRONTEND                                              |
|                                (React 19 + Vite + Tailwind + Radix UI)                             |
|       [RepoListPage] ───> [RepoDetailPage] (Tabs: Ask, Symbols, Dead Code, Review, Summaries)      |
+--------------------------------------------------+-------------------------------------------------+
                                                   | HTTP (fetch / REST JSON)
                                                   v
+----------------------------------------------------------------------------------------------------+
|                                           BACKEND (FastAPI)                                        |
|  [Middleware: Timing, RequestID, CORS, ErrorHandler] ──> [API Routers / Controllers: api.py]       |
+--------------------------------------------------+-------------------------------------------------+
          |                                        |                                        |
          v Ingestion Flow                         v Search & Q&A Flow                      v LLM Auxiliary
+----------------------+         +-------------------------------------+         +-------------------+
| Tree-sitter Parser   |         | Hybrid Search (hybrid_search.py)    |         | Anthropic / OpenAI|
| (Python/JS/TS AST)   |         | 1. Qdrant ANN Vector Search         |         | - File Review     |
| Symbols + Calls      |         | 2. In-Memory BM25 Search            |         | - Folder Summary  |
+----------+-----------+         | 3. Reciprocal Rank Fusion (RRF)     |         | - Grounded Gen    |
           |                     | 4. Verification-Grounded LLM Prompt |         +-------------------+
           v                     +------------------+------------------+
+----------------------+                            |
| Persistence Layer    | <──────────────────────────+
| - Postgres (SQLAlchemy 2.0): Repos, Files, Symbols, Conversations
| - Qdrant (Vector Store): Symbol embeddings (1536-dim, Cosine)
| - Local Process Cache: BM25Okapi corpus index
+----------------------------------------------------------------------------------------------------+
```

### Data Layer Architecture
1. **Entities & Relationships**:
   * `repos` (1) ───< `files` (M) ───< `symbols` (M)
   * `repos` (1) ───< `conversations` (M)
2. **Schema & Indices**:
   * `ix_files_repo_id_path` on `files (repo_id, path)`
   * `ix_symbols_file_id` on `symbols (file_id)`
   * `ix_symbols_name` on `symbols (name)`
3. **Consistency Concerns**:
   * Missing database-level `ON DELETE CASCADE` on `Symbol.file_id` and `Conversation.repo_id`.
   * Synchronization between Postgres symbols and Qdrant points during re-ingestion.

---

## 3. Current Implementation Inventory

| Component | Status | Evidence | Missing Work | Severity |
| :--- | :--- | :--- | :--- | :--- |
| **AST Parser (`parser.py`)** | **COMPLETE** | Full Tree-sitter AST extraction for Python, JS, and TS functions/classes/methods with line spans and call extraction. | Unit test coverage for edge cases (closures, syntax errors). | Low |
| **Repo Ingest Pipeline (`pipeline.py`)** | **PARTIALLY COMPLETE** | Clones shallow git repos, discovers files, extracts symbols, writes to DB. | Background task receives request-scoped DB session; lacks transactional rollback on partial failure. | **High** |
| **Embeddings & Vectorstore (`embeddings.py`, `vectorstore.py`)** | **COMPLETE** | Composite text generation, OpenAI embedding batching with Tenacity retries, Qdrant collection upsert/search. | Isolation of Qdrant client connection handling during startup. | Low |
| **Hybrid Search & RRF (`hybrid_search.py`, `bm25_search.py`, `rrf.py`)** | **MOSTLY COMPLETE** | Parallel vector search + Okapi BM25 rank fusion via 1/(k+rank). In-memory BM25 cache. | Empty corpus edge case guard (`ZeroDivisionError`); cache invalidation tests. | Medium |
| **Citation Verification (`generation.py`, `ask.py`)** | **MOSTLY COMPLETE** | Claude/GPT generation prompt with numbered citations `[N]`, parsed and verified against retrieved set. | Query decomposition runs synchronous LLM call before search; needs error resilience. | Medium |
| **Dead Code Detection (`dead_code.py`)** | **MOSTLY COMPLETE** | Name-based cross-referencing against extracted AST `calls`. | Documented as heuristic; needs integration tests. | Low |
| **File Review & Folder Summaries (`review.py`, `summarize.py`)** | **MOSTLY COMPLETE** | File-level LLM prompt with JSON parsing; folder-level signature rollups with stride sampling. | Typing mismatches on SQLAlchemy columns; requires API key validation. | Low |
| **Database & Migrations (`models.py`, `alembic/`)** | **PARTIALLY COMPLETE** | SQLAlchemy 2.0 declarative models and initial Alembic revision `be7e58912ca2`. | Missing DB-level `ON DELETE CASCADE`; `Conversation` missing cascade relationship on `Repo`. | **High** |
| **API Endpoints (`api.py`)** | **PARTIALLY COMPLETE** | Full CRUD, health, Q&A, and review endpoints defined. | Background task DB session bugs; mismatch with health check probe. | **High** |
| **Automated Test Suite (`backend/tests/`)** | **BROKEN** | 5 failed, 3 errors out of 8 tests in `test_api.py`. Missing SQLite thread-safety flags. | Fix test harness fixtures; write unit tests for parsing, retrieval, and fusion. | **Critical** |
| **Frontend UI (`frontend/src/`)** | **MOSTLY COMPLETE** | Clean React 19 + Tailwind + shadcn/ui dashboard, tabbed repository detail view, polling status hook. | `SymbolsPanel.jsx` pagination mismatch; error boundary for failed API calls. | Medium |
| **Docker & Deployment (`docker-compose.yml`, `Dockerfile`)** | **PARTIALLY COMPLETE** | Multi-container setup for Postgres 16, Qdrant, FastAPI, and Vite/Nginx frontend. | Docker healthcheck fails due to missing `/health` base route. | **High** |

---

## 4. Production Readiness Review

### 1. Architecture & Concurrency
* **Issue**: FastAPI's `BackgroundTasks` run in the same process after returning HTTP 202. Passing `db: Session` from the dependency `get_db` means the session is closed in the request `finally` block before or while the background task runs.
* **Remedy**: Tasks must instantiate independent sessions via `with SessionLocal() as db:` inside the background task worker.

### 2. Database & Data Integrity
* **Foreign Key Cascades**: In `reingestion.py`, calling `db.query(File).filter(...).delete()` executes a direct SQL `DELETE FROM files`, violating the `symbols_file_id_fkey` constraint. Both ORM models and Alembic migrations must declare `ondelete="CASCADE"`.
* **Transaction Boundaries**: Bulk insertions in `pipeline.py` commit every 50 files. If an unhandled exception occurs on file 51, the repo is marked `failed` but previous files/symbols remain in Postgres, leaving partial corrupted state.

### 3. Testing Quality & CI/CD
* `backend/tests/conftest.py` configures SQLite in-memory without `check_same_thread=False` and `StaticPool`, causing thread collision errors under `TestClient`.
* `test_api.py` references nonexistent symbols `ingest_repo_task` and `delete_collection` during monkeypatching.
* Zero test coverage exists for AST parser tokenization, BM25 ranking, RRF edge cases, or citation regex verification.

### 4. Developer Experience & Type Safety
* `mypy backend/app/` outputs **45 type errors** across 15 files, primarily due to untyped SQLAlchemy 2.0 column assignments and missing `Optional` types in generation prompts.
* `ruff check backend/` reports **25 lint/import ordering errors**.

### 5. Deployment & Containerization
* Docker healthcheck executes `urllib.request.urlopen('http://localhost:8000/health')`, which returns 404 because `app/health.py` only implements `/health/live` and `/health/ready`.

---

## 5. Critical Issues (Ranked by Impact)

1. **Broken Test Suite**: Running `pytest tests/` fails immediately due to test fixture configuration and incorrect mock targets.
2. **FastAPI Background Tasks Session Closed Bug**: Background ingestion and embedding crash unpredictably in production due to closed request DB sessions.
3. **Database Cascade Deletion Failure**: Re-ingestion and repo deletion trigger SQL foreign key constraint errors when deleting parent rows.
4. **Health Check Mismatch**: Docker Compose container marked unhealthy due to missing base `/health` route.
5. **Type Safety & Lint Failures**: 45 Mypy type errors and 25 Ruff lint failures breaking CI pipeline.
6. **Symbols Pagination Contract Mismatch**: Backend returns paginated dictionary, frontend UI displays only first 20 symbols without pagination controls.
7. **Empty Corpus BM25 Crash Risk**: Repositories with no parseable symbols cause `ZeroDivisionError` in BM25Okapi initialization.
8. **Missing Transaction Rollback in Ingest Failure**: Failed ingestion runs leave orphaned files and symbols in the database.
9. **Query Decomposition Resilience**: Unhandled failure in query decomposition LLM call can stall the `/ask` pipeline.
10. **Hardcoded Frontend Build Argument**: `VITE_API_BASE_URL` baked into static assets at build time requires image rebuild on domain change.

---

## 6. MVP Boundary Definition

### MUST HAVE (Blocks Production MVP)
* Fix test harness and make `pytest` pass cleanly with 80%+ coverage across core IR and API modules.
* Fix background task DB session lifecycles (`SessionLocal` inside workers).
* Fix database cascade deletion rules in models and Alembic migrations.
* Add base `/health` endpoint to satisfy Docker health checks.
* Resolve all 45 Mypy type errors and 25 Ruff lint errors.
* Fix frontend symbols pagination to view full symbol catalogs.
* Add empty corpus guard for BM25 and hybrid search.

### SHOULD HAVE (Post-MVP Hardening)
* Client-side toast notifications for background status transitions.
* Basic API key authentication middleware.
* Token count estimation and budget guard for LLM review/summaries.

### LATER / DO NOT BUILD YET
* Celery / Redis distributed task queue (unnecessary complexity for solo/small team deployment).
* Neo4j call-graph database (keep name-based AST calls heuristic for MVP).
* Cross-encoder reranker models (Cohere / local neural models).
* Multi-user OAuth authorization.

---

## 7. Dependency Graph

```
[1. Fix Test Fixtures & Harness]
               │
               ▼
[2. Database Constraints & Cascades] ───> [3. Background Task DB Session Fix]
               │                                           │
               └───────────────────┬───────────────────────┘
                                   ▼
                [4. Core IR Pipeline Fixes & Guards]
                 (BM25 empty corpus, Query Decomp)
                                   │
                                   ▼
                [5. API Endpoint Corrections & Health]
                                   │
                                   ▼
                [6. Core Unit & Integration Test Suite]
               (Parser, Ingest, BM25, RRF, Citation, Ask)
                                   │
                                   ▼
                [7. Type Safety (Mypy) & Lint (Ruff) Cleanup]
                                   │
                                   ▼
                [8. Frontend Symbols Pagination & Error State]
                                   │
                                   ▼
                [9. End-to-End Container & Docker Validation]
```

---

## 8. Phased Implementation Plan & 9. Atomic Task Breakdown

### Phase 1 — Test Harness & Database Integrity
**Objective**: Establish a working SQLite/Postgres test harness and fix schema cascade deletion rules.  
**Why now**: All subsequent changes must be verified against working automated tests.

* **Task 1.1: Fix SQLite Test Fixtures in [conftest.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/tests/conftest.py)**
  * **Goal**: Enable thread-safe in-memory SQLite testing with `StaticPool` and `check_same_thread=False`.
  * **Files**: [conftest.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/tests/conftest.py)
  * **Implementation**: Configure `create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)`.
  * **Definition of Done**: `pytest` fixtures run without thread ownership errors.

* **Task 1.2: Add Database Cascade Deletes to Models and Migrations**
  * **Goal**: Ensure deleting a `Repo` or `File` cleanly cascades to `Symbol`, `File`, and `Conversation`.
  * **Files**: [models.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/models.py), [alembic/versions/](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/alembic/versions/)
  * **Implementation**: Add `ondelete="CASCADE"` to `ForeignKey` definitions for `File.repo_id`, `Symbol.file_id`, and `Conversation.repo_id`. Add cascade relationship on `Repo.conversations`. Generate new Alembic migration.
  * **Definition of Done**: Direct deletion of `Repo` or `File` succeeds in Postgres and SQLite without constraint errors.

---

### Phase 2 — Background Task Session Lifecycle & Ingestion Robustness
**Objective**: Eliminate session-closed race conditions and guarantee transactional integrity during ingestion and re-ingestion.  
**Why now**: Ingestion and embedding are the foundation of all data in Atlas.

* **Task 2.1: Isolate DB Sessions in Background Workers**
  * **Goal**: Background tasks manage their own SQLAlchemy session lifecycle.
  * **Files**: [api.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/api.py), [pipeline.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/pipeline.py), [embed_pipeline.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/embed_pipeline.py), [reingestion.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/reingestion.py)
  * **Implementation**: Remove `db: Session` parameter from `ingest_repository` and `embed_repository`. Have functions create and manage `SessionLocal()` via context managers. Update `api.py` invocation signatures.
  * **Definition of Done**: `create_repo` and `trigger_embedding` run background tasks to completion without accessing closed sessions.

* **Task 2.2: Add Ingestion Transaction Rollback & Cleanup**
  * **Goal**: Prevent partial orphaned records if cloning or parsing fails mid-process.
  * **Files**: [pipeline.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/pipeline.py)
  * **Implementation**: Wrap symbol insertion in a single atomic transaction or rollback inserted files/symbols if an unhandled error occurs before setting `status = "failed"`.
  * **Definition of Done**: A failed ingestion leaves no orphaned files/symbols in the database.

---

### Phase 3 — Information Retrieval & Search Robustness
**Objective**: Harden BM25 search, query decomposition, and citation generation against edge cases.  
**Why now**: Ensures query pipeline reliability before wiring end-to-end integration tests.

* **Task 3.1: Guard BM25 Against Empty Corpus**
  * **Goal**: Prevent crashes when indexing or querying a repo with zero extracted symbols.
  * **Files**: [bm25_search.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/bm25_search.py), [hybrid_search.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/hybrid_search.py)
  * **Implementation**: Return an empty `BM25Index` and empty search results if `tokenized_corpus` is empty.
  * **Definition of Done**: `build_bm25_index([])` does not throw an exception and queries return `[]`.

* **Task 3.2: Query Decomposition Fallback & Resilience**
  * **Goal**: Prevent LLM decomposition errors from blocking question answering.
  * **Files**: [query_decomposition.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/query_decomposition.py), [ask.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/ask.py)
  * **Implementation**: Handle API timeouts/errors gracefully and immediately fall back to `[question]`.
  * **Definition of Done**: `/ask` endpoint functions normally even when query decomposition fails.

---

### Phase 4 — API & Healthcheck Alignment
**Objective**: Fix endpoint contracts, mock targets, and routing definitions.  
**Why now**: Aligns backend with Docker container checks and frontend expectations.

* **Task 4.1: Add Base `/health` Endpoint**
  * **Goal**: Ensure Docker health checks succeed.
  * **Files**: [health.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/health.py)
  * **Implementation**: Add `@router.get("")` returning `{"status": "ok"}` on `/health`.
  * **Definition of Done**: `GET /health` returns HTTP 200 `{"status": "ok"}`.

* **Task 4.2: Fix `test_api.py` Mock Targets**
  * **Goal**: Restore API test execution.
  * **Files**: [test_api.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/tests/test_api.py)
  * **Implementation**: Update monkeypatch targets to `app.api.ingest_repository` and `app.api.delete_repo_collection`.
  * **Definition of Done**: Existing API tests in `test_api.py` pass without errors.

---

### Phase 5 — Core Unit & Integration Test Suite
**Objective**: Provide 80%+ verified test coverage for all core engine modules.  
**Why now**: Validates the mathematical and structural correctness of the entire platform.

* **Task 5.1: Write Parser Unit Tests (`test_parser.py`)**
  * **Goal**: Validate AST extraction for Python, JS, and TS constructs.
  * **Files**: `backend/tests/test_parser.py`
  * **Tests**: Test classes, async functions, arrow functions, methods, docstrings, calls, line spans.
  * **Definition of Done**: 100% parser branch coverage.

* **Task 5.2: Write Search & Fusion Tests (`test_search.py`)**
  * **Goal**: Validate BM25 tokenization, RRF rank fusion, and hybrid search.
  * **Files**: `backend/tests/test_search.py`
  * **Tests**: CamelCase/snake_case tokenization, RRF score decay calculation, reciprocal rank order.
  * **Definition of Done**: RRF math verified with unit tests.

* **Task 5.3: Write Citation Verification Tests (`test_generation.py`)**
  * **Goal**: Validate citation parsing and unverified marker filtering.
  * **Files**: `backend/tests/test_generation.py`
  * **Tests**: Valid markers `[1]`, invalid hallucinated markers `[99]`, multi-citation extraction `[1][2]`.
  * **Definition of Done**: Verifiably drops hallucinated citations.

---

### Phase 6 — Type Safety (Mypy) & Code Quality (Ruff)
**Objective**: Fix all 45 Mypy errors and 25 Ruff lint errors.  
**Why now**: Satisfies CI checks and eliminates runtime typing bugs.

* **Task 6.1: Resolve Mypy Type Annotations**
  * **Files**: [parser.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/parser.py), [generation.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/generation.py), [bm25_search.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/bm25_search.py), [query.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/query.py), [api.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/app/api.py)
  * **Definition of Done**: `mypy backend/app/` exits with code 0 (zero errors).

* **Task 6.2: Format & Lint Codebase with Ruff**
  * **Files**: All backend Python files.
  * **Definition of Done**: `ruff check backend/` exits with code 0.

---

### Phase 7 — Frontend Integration & Pagination
**Objective**: Align UI symbol browsing with paginated API responses.  
**Why now**: Ensures users can browse large repositories without data truncation.

* **Task 7.1: Add Pagination to SymbolsPanel**
  * **Files**: [SymbolsPanel.jsx](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/frontend/src/components/SymbolsPanel.jsx), [api.js](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/frontend/src/lib/api.js)
  * **Implementation**: Support page navigation (Previous/Next, page numbers) and update API call with `page` and `page_size`.
  * **Definition of Done**: Symbol catalog displays page controls and navigates across all extracted symbols.

---

## 10. Verification Strategy

### Automated Verification
```bash
# 1. Run backend linter
ruff check backend/

# 2. Run type checker
mypy backend/app/

# 3. Run complete test suite with coverage
pytest backend/tests/ --cov=app --cov-report=term-missing

# 4. Frontend lint and build verification
cd frontend && npm run lint && npm run build
```

### Manual & E2E Verification
1. **Health Verification**: `curl http://localhost:8000/health` -> `{"status": "ok"}`
2. **Ingestion & Status Polling**: Ingest a public repository (e.g., `https://github.com/pallets/flask`). Verify status moves `pending` -> `cloning` -> `parsing` -> `ready`.
3. **Embedding Pipeline**: Trigger embedding. Verify status moves `embedding` -> `indexed`.
4. **Q&A & Citation Integrity**: Ask "How does request routing work in Flask?". Verify returned answer displays clickable citation badges matching real files and line numbers.
5. **Re-ingestion & Deletion**: Trigger re-ingestion. Confirm Postgres and Qdrant reset cleanly without foreign key violations.

---

## 11. Final MVP Definition & Readiness Assessment

### Current Maturity Assessment
* **Architecture**: 8.5/10 (Strong separation of IR concerns, modular design)
* **Backend**: 7.0/10 (Solid implementation, but background session lifecycle bug must be fixed)
* **Database**: 7.0/10 (Clean schema, needs cascade deletion constraints)
* **Testing**: 2.5/10 (Broken test harness, 8 stub tests, 46% coverage)
* **Frontend**: 8.5/10 (Polished UI, needs pagination controls)
* **Type Safety & Lint**: 6.0/10 (45 Mypy errors, 25 Ruff errors)
* **Deployment Readiness**: 6.5/10 (Health check 404 mismatch)
* **Overall MVP Readiness**: **6.5 / 10**

### Definition of "Atlas MVP Complete" Checklist
- [ ] `pytest tests/` runs 30+ tests across all modules with 0 failures and >80% coverage.
- [ ] `mypy backend/app/` passes with 0 errors.
- [ ] `ruff check backend/` passes with 0 errors.
- [ ] `docker compose up --build` starts all 4 containers with green health checks.
- [ ] End-to-end ingest -> embed -> ask flow verified on real repository with verified citations.
- [ ] Re-ingest and delete operations execute without foreign key violations.

---

## 12. Recommended Next Action

The review and implementation plan are complete.

**Recommended Immediate Action**: Execute **Phase 1, Task 1.1** to fix the test harness in [conftest.py](file:///c:/Users/bsass/OneDrive/Desktop/atlas-production/backend/tests/conftest.py) so we have a reliable automated test foundation before modifying application code.

Please confirm to proceed with Task 1.1.