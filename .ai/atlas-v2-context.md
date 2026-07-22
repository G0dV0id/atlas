You are enhancing an existing, working codebase called Atlas — an AI-powered codebase Q&A system. The codebase is complete, tested against real data, and must not be broken. Your job is to ADD capabilities, not rewrite what exists.

============================
PROJECT CONTEXT
============================

Atlas ingests a GitHub repository, parses it into AST-derived symbols (functions/classes/methods) using Tree-sitter, embeds those symbols using OpenAI's text-embedding-3-small, indexes them in Qdrant for vector search, combines vector search with BM25 keyword search via Reciprocal Rank Fusion, and answers natural-language questions using Anthropic Claude with structurally verified citations.

Tech stack:
- Backend: FastAPI (Python 3.12), SQLAlchemy 2.0, PostgreSQL 16, Qdrant v1.11, OpenAI SDK, Anthropic SDK, Tree-sitter, rank_bm25, tenacity
- Frontend: React + Vite + Tailwind CSS + shadcn/ui (Radix primitives), served via nginx in Docker
- Orchestration: Docker Compose (postgres, qdrant, backend, frontend)

============================
EXISTING FILE INVENTORY
============================

Backend (backend/app/) — 19 files, DO NOT rewrite any of these:

1.  api.py          — FastAPI app, 16 endpoints, CORS middleware, BackgroundTasks for async ops
2.  models.py       — SQLAlchemy schema: Repo → File → Symbol, with JSON calls column
3.  db.py           — Engine/session management, create_all at startup
4.  ingest.py       — Shallow git clone, file discovery, extension filtering, size limits
5.  parser.py       — Tree-sitter AST extraction for Python/JS/TS (largest file, 17.6KB)
6.  pipeline.py     — Orchestrates clone → parse → persist with status transitions
7.  embeddings.py   — Composite text builder + batched OpenAI embedding calls with retry
8.  vectorstore.py  — Per-repo Qdrant collection management (HNSW, cosine distance)
9.  embed_pipeline.py — Orchestrates embed → Qdrant upsert with status transitions
10. query.py        — Raw vector retrieval (no LLM), used to verify retrieval quality
11. bm25_search.py  — BM25 keyword search with camelCase/snake_case-aware tokenizer
12. rrf.py          — Reciprocal Rank Fusion (k=60), rank-position-only combination
13. hybrid_search.py — Runs both search systems, fuses via RRF, hydrates from Postgres
14. generation.py   — LLM prompt construction + citation parsing + verification
15. ask.py          — Thin orchestration: hybrid_search → generation → structured response
16. dead_code.py    — Name-based dead-code heuristic with entry-point allowlist
17. review.py       — Per-file LLM review (bugs, error handling, duplication, security)
18. summarize.py    — Folder-level responsibility summaries with symbol sampling

Frontend (frontend/src/) — 12 files:

1.  App.jsx                       — React Router routes
2.  main.jsx                      — Entry point
3.  index.css                     — shadcn/ui theme (CSS variables)
4.  lib/api.js                    — Centralized API client (1:1 mapping to backend endpoints)
5.  lib/utils.js                  — shadcn cn() helper
6.  hooks/useRepoStatus.js        — Polls repo status while in-progress
7.  components/AddRepoDialog.jsx  — GitHub URL ingestion dialog
8.  components/StatusBadge.jsx    — Pipeline status display
9.  components/AskPanel.jsx       — Chat UI with inline verified citations
10. components/SymbolsPanel.jsx   — Browse extracted symbols
11. components/DeadCodePanel.jsx  — Dead-code candidate listing
12. components/ReviewPanel.jsx    — File picker + LLM review findings
13. components/FolderSummaryPanel.jsx — Folder picker + summary
14. pages/RepoListPage.jsx        — Repo list with live polling
15. pages/RepoDetailPage.jsx      — Tabbed detail view (Ask, Symbols, Dead Code, Review, Folders)
16. components/ui/                — shadcn/ui primitives (button, card, dialog, tabs, badge, etc.)

============================
DEVELOPMENT RULES
============================

1. APPEND-FIRST: Create new files for new functionality. Only modify existing files for:
   - Import statements (adding new imports)
   - Registration calls (registering new middleware, routes, or components)
   - Swapping hardcoded values for config references (e.g., os.getenv → settings.X)
   - Adding 3-10 lines to wire new functionality into existing flow
   Never refactor, restructure, or reformat existing code.

2. PRESERVE ALL COMMENTS: The existing codebase has extensive docstrings and inline comments explaining design rationale. Never remove, modify, or rephrase any existing comment or docstring.

3. MATCH EXISTING STYLE:
   - Backend: type hints on all function signatures, dataclasses for structured return types, module-level docstrings explaining theory/rationale, logging via `logging.getLogger("atlas.<module>")`
   - Frontend: named exports for components, JSDoc comments on non-trivial functions, shadcn/ui component patterns, Lucide icons
   - All: explicit error handling (try/except per operation, not broad catches), f-string logging

4. PRE-COMMIT GATES: Before any commit, ensure:
   - `ruff check backend/` passes (no lint errors)
   - `ruff format --check backend/` passes (formatting consistent)
   - `mypy backend/app/` passes (no type errors on new files)
   - `pytest backend/tests/ -x -q` passes (no test failures)
   - `cd frontend && npm run build` succeeds (zero build errors)
   - No secrets in committed files (no API keys, passwords, tokens)

5. CONFIGURATION: All new env vars go into backend/app/config.py as fields on the Pydantic BaseSettings class. Never read os.getenv() directly in new code.

6. ERROR HANDLING: All new API errors use the error taxonomy (backend/app/errors.py), not raw HTTPException. Each error has a machine-readable error_code and appropriate HTTP status.

7. TESTING: Every new backend module gets a corresponding test file in backend/tests/. Tests use the shared fixtures from conftest.py (in-memory DB, mock API clients).

8. METRICS: Any new code that calls an external API (OpenAI, Anthropic) must record token usage via the metrics module.

============================
IMPLEMENTATION PHASES
============================

Execute phases in order. Each phase is a self-contained set of changes that can be committed and verified independently.

--- PHASE 0: Pre-commit Gates ---
Goal: Protect everything that follows.
Files to create:
  - backend/pyproject.toml (ruff + mypy + pytest config)
  - backend/.pre-commit-config.yaml
  - backend/tests/__init__.py
  - backend/tests/conftest.py (fixtures: db session, mock clients, sample data factories)
  - .github/workflows/ci.yml
Files to modify:
  - backend/requirements.txt (append: ruff, mypy, pytest, pytest-cov, httpx, pre-commit)
  - frontend/package.json (add lint/typecheck scripts)
Verify: `pre-commit run --all-files` passes.

--- PHASE 1: Centralized Configuration ---
Goal: One source of truth for all settings.
Files to create:
  - backend/app/config.py
Files to modify (2-4 lines each):
  - db.py, embeddings.py, generation.py, review.py, summarize.py, vectorstore.py, api.py, pipeline.py
  Replace: os.getenv("X", default) → from app.config import settings; settings.x
Verify: Backend starts successfully. All existing functionality unchanged.

--- PHASE 2: Middleware & Observability ---
Goal: Every request gets a correlation ID, timing, and structured error responses.
Files to create:
  - backend/app/middleware/__init__.py
  - backend/app/middleware/request_id.py
  - backend/app/middleware/timing.py
  - backend/app/middleware/error_handler.py
  - backend/app/errors.py
  - backend/app/logging_config.py
  - backend/app/health.py
Files to modify:
  - api.py: register middleware stack, replace HTTPException with typed errors, add health routes
Verify: Every response has X-Request-ID and X-Response-Time-Ms headers. /health/ready checks Postgres+Qdrant.

--- PHASE 3: API Hardening ---
Goal: Pagination, rate limiting, re-ingestion, Alembic.
Files to create:
  - backend/app/pagination.py
  - backend/app/api_models.py
  - backend/app/reingestion.py
  - backend/app/rate_limiter.py
  - backend/alembic.ini + backend/alembic/
Files to modify:
  - api.py: add pagination params, new endpoints, rate limiter dependency
  - db.py: add run_migrations() alongside existing create_all()
Verify: GET /repos/{id}/symbols?page=1&page_size=20 returns paginated response. POST /repos/{id}/reingest works.

--- PHASE 4: Enhanced Retrieval ---
Goal: Better answers through re-ranking, query decomposition, and conversation memory.
Files to create:
  - backend/app/reranker.py
  - backend/app/query_decomposition.py
  - backend/app/conversation.py
  - backend/app/symbol_graph.py
Files to modify:
  - hybrid_search.py: optional reranker call after RRF
  - ask.py: optional query decomposition, conversation context
  - api.py: new endpoints (callers/callees, conversation_id param)
  - frontend AskPanel.jsx: send conversation_id
Verify: Follow-up questions reference prior context. Re-ranked results show improved precision on manual spot-checks.

--- PHASE 5: Analytics & Cost Tracking ---
Goal: Know what's happening and what it costs.
Files to create:
  - backend/app/metrics.py
  - backend/app/cost_tracker.py
  - frontend/src/components/CostPanel.jsx
Files to modify:
  - embeddings.py, generation.py, review.py, summarize.py: record token usage after each API call
  - api.py: add /metrics and /repos/{id}/costs endpoints
  - RepoDetailPage.jsx: add Costs tab
Verify: GET /metrics returns token counts. GET /repos/{id}/costs returns USD estimates.

--- PHASE 6: Testing ---
Goal: Confidence in every module.
Files to create:
  - backend/tests/test_parser.py
  - backend/tests/test_bm25.py
  - backend/tests/test_rrf.py
  - backend/tests/test_generation.py
  - backend/tests/test_dead_code.py
  - backend/tests/test_api.py
  - backend/tests/test_ingest.py
  - frontend/src/__tests__/AskPanel.test.jsx
Verify: `pytest backend/tests/ -v` — all pass. Coverage report shows >80% on new modules.

--- PHASE 7: Frontend Enhancements ---
Goal: Better UX without touching backend.
Files to create:
  - frontend/src/components/CodeViewer.jsx
  - frontend/src/components/SearchBar.jsx
  - frontend/src/components/DependencyGraph.jsx
  - frontend/src/components/RepoStats.jsx
  - frontend/src/components/ExportButton.jsx
  - frontend/src/components/ErrorBoundary.jsx
  - frontend/src/hooks/useDebounce.js
Files to modify:
  - AskPanel.jsx: clickable citation → CodeViewer expansion
  - RepoDetailPage.jsx: add stats card, wrap tabs in ErrorBoundary
Verify: `npm run build` succeeds. Manual smoke test of new components.

--- PHASE 8: Deployment Hardening ---
Goal: Auth, task queue, backups.
Files to create:
  - docker-compose.prod.yml
  - backend/app/tasks.py (Celery wrappers)
  - backend/app/auth.py (API key middleware)
  - backend/app/backup.py
  - .github/workflows/backup.yml
Files to modify:
  - api.py: swap BackgroundTasks for Celery (feature-flagged)
  - requirements.txt: append celery, redis
  - docker-compose.yml: add redis service
Verify: `docker compose -f docker-compose.prod.yml up --build` starts all services including Redis. Auth rejects requests without valid API key.

============================
CRITICAL REMINDERS
============================

- The parser.py file is 17.6KB and handles complex AST traversal. Do NOT touch it unless explicitly adding a new language grammar.
- The generation.py citation verification logic is the most important engineering decision in the project. Do NOT simplify or "optimize" it.
- The BM25 tokenizer handles camelCase and snake_case splitting. Do NOT replace it with a generic tokenizer.
- The RRF k=60 constant is from the original academic paper (Cormack et al., 2009). Do NOT tune it without empirical evaluation.
- Qdrant point IDs = Postgres Symbol IDs. This invariant must be maintained in all new code.
- The frontend uses shadcn/ui patterns (Radix primitives + Tailwind). New components must follow the same pattern.
- Every module docstring in the existing codebase explains WHY, not just WHAT. New modules must do the same.
