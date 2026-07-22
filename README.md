# Atlas — Production Build

An AI-powered codebase Q&A system: ingest a GitHub repo, get citation-grounded
answers to questions about it, plus dead-code detection, LLM-assisted review,
and folder-level architecture summaries.

Full stack: **React + Vite + Tailwind + shadcn/ui** frontend, **FastAPI**
backend, **Postgres** (structured data), **Qdrant** (vector search),
**OpenAI** embeddings, **Anthropic** generation.

---

## What was actually verified before this was handed to you

Per the no-vibe-coding discipline this project started with, nothing here
was written and assumed to work:

- **Backend**: every module (19 files) imports cleanly; the full FastAPI
  app was run through `TestClient` against **the real Flask GitHub repo**
  — 80 files, 926 real symbols ingested, embedded (with a stubbed
  embedding call, since no API key exists in the build sandbox — every
  surrounding line ran for real), searched via BM25 and RRF fusion
  (verified against hand-checked ranking behavior), and served through
  `/ask` end-to-end with a mocked LLM response proving the full
  retrieval → prompt → citation-verification chain wires together
  correctly. Dead-code detection found real, plausible candidates
  (matching documented false-positive categories exactly, not bugs).
- **Frontend**: `npm run build` succeeds cleanly (1865 modules
  transformed, zero errors) against the exact source in this package —
  every shadcn/ui component, every Radix primitive wiring, every
  `@/...` import path actually resolves.
- **Not tested**: live network calls to the real OpenAI/Anthropic APIs
  (no credentials in the build sandbox) and a live browser render of the
  UI. You'll want to smoke-test both once you add your API keys — see
  "First run checklist" below.

---

## Architecture

```
┌─────────────┐      ┌──────────────┐      ┌─────────────┐
│   Frontend   │─────▶│   Backend    │─────▶│  Postgres   │
│ React/Vite   │ HTTP │   FastAPI    │      │ (structured │
│ served via   │      │              │      │    data)    │
│    nginx     │      │              │─────▶│   Qdrant    │
└─────────────┘      └──────┬───────┘      │  (vectors)  │
                             │              └─────────────┘
                    ┌────────┴────────┐
                    │  OpenAI (embed)  │
                    │ Anthropic (gen)  │
                    └─────────────────┘
```

**Data flow**: a repo is cloned and parsed into AST-derived symbols
(functions/classes/methods) stored in Postgres. Symbols are embedded and
indexed in Qdrant. A question triggers hybrid search (vector search +
BM25, fused via Reciprocal Rank Fusion) against Qdrant/Postgres, and the
top results are sent to Claude with numbered citation markers, which are
verified against the actual retrieved set before being shown to the user.

See `backend/README_THEORY.md` for the full conceptual grounding behind
every one of these steps (AST chunking, embeddings/cosine similarity,
HNSW, BM25, RRF, citation-grounding) — this file covers *running* the
system; that one covers *why it's built this way*.

---

## Prerequisites

- Docker and Docker Compose
- An OpenAI API key (for embeddings)
- An Anthropic API key (for generation, review, and summaries)

---

## Quick start (recommended: full Docker Compose)

```bash
# 1. Configure API keys
cp .env.example .env
# edit .env and fill in OPENAI_API_KEY and ANTHROPIC_API_KEY

# 2. Build and start everything
docker compose up --build

# 3. Open the dashboard
open http://localhost:3000
```

That's it — Postgres, Qdrant, the FastAPI backend, and the React frontend
all start together. The backend is also directly reachable at
`http://localhost:8000` (interactive API docs at `http://localhost:8000/docs`).

### First run checklist

1. Open `http://localhost:3000` — you should see an empty repo list.
2. Click **Ingest repo**, paste a small-to-medium public GitHub repo URL
   (e.g. `https://github.com/pallets/flask`), submit.
3. Watch the status badge progress: `Pending` → `Cloning` → `Parsing` →
   `Ready to embed`. This page polls automatically — no refresh needed.
4. Click **Embed repo**. Status moves to `Embedding` → `Indexed`. This
   step calls the OpenAI API for every extracted symbol — for a
   medium-sized repo (500-1000 symbols) this typically takes under a
   minute and costs well under $0.01 with `text-embedding-3-small`.
5. Once `Indexed`, the **Ask** tab activates. Ask a real question about
   the repo and confirm the citations shown actually point to relevant
   code (click through file paths/line numbers to verify).
6. Try the **Dead code**, **Review**, and **Folder summaries** tabs —
   Review and Folder summaries call the Anthropic API on demand per
   file/folder you select, so they're not pre-computed at ingest time.

If step 4 or 5 fails, check `docker compose logs backend` — the most
common causes are a missing/invalid API key or a rate limit.

---

## Running without Docker (local development)

Useful for faster iteration on either the frontend or backend alone.

### Backend

```bash
cd backend

# Start just the data stores
docker compose -f ../docker-compose.yml up postgres qdrant -d
# (or run Postgres/Qdrant however you already have them)

python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# edit .env: at minimum set OPENAI_API_KEY, ANTHROPIC_API_KEY;
# DATABASE_URL/QDRANT_URL defaults already point at localhost

export $(cat .env | grep -v '^#' | xargs)
uvicorn app.api:app --reload
```

Backend now runs at `http://localhost:8000` with hot reload.

### Frontend

```bash
cd frontend
npm install

cp .env.example .env
# defaults to VITE_API_BASE_URL=http://localhost:8000, correct for the
# local backend setup above

npm run dev
```

Frontend now runs at `http://localhost:5173` with hot reload. Note this
is a **different port** than the Docker Compose setup (`:3000`) — if you
mix-and-match (e.g. Docker backend + local frontend), update
`ATLAS_CORS_ORIGINS` on the backend and `VITE_API_BASE_URL` on the
frontend accordingly.

---

## Project structure

```
atlas-production/
├── docker-compose.yml       # orchestrates all four services
├── .env.example              # API keys for docker compose
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── .env.example
│   └── app/
│       ├── api.py            # FastAPI app, all endpoints
│       ├── models.py         # Postgres schema (Repo/File/Symbol)
│       ├── db.py             # SQLAlchemy engine/session
│       ├── ingest.py         # repo cloning + file filtering   (Week 1)
│       ├── parser.py         # Tree-sitter AST extraction      (Week 1)
│       ├── pipeline.py       # orchestrates ingest -> parse     (Week 1)
│       ├── embeddings.py     # composite text + OpenAI calls   (Week 2)
│       ├── vectorstore.py    # Qdrant collection management    (Week 2)
│       ├── embed_pipeline.py # orchestrates embed -> index      (Week 2)
│       ├── query.py          # raw retrieval, no LLM            (Week 2)
│       ├── bm25_search.py    # keyword search                  (Week 3)
│       ├── rrf.py            # Reciprocal Rank Fusion           (Week 3)
│       ├── hybrid_search.py  # vector + BM25 fusion             (Week 3)
│       ├── generation.py     # prompting + citation verification(Week 3)
│       ├── ask.py            # full question -> answer pipeline (Week 3)
│       ├── dead_code.py      # name-based dead code heuristic   (Week 4)
│       ├── review.py         # LLM-assisted file review         (Week 4)
│       └── summarize.py      # folder responsibility summaries  (Week 4)
└── frontend/
    ├── Dockerfile             # multi-stage: Vite build -> nginx
    ├── nginx.conf
    ├── package.json
    ├── vite.config.js         # @ path alias, dev server config
    ├── tailwind.config.js
    ├── .env.example
    └── src/
        ├── App.jsx             # react-router routes
        ├── main.jsx
        ├── index.css           # shadcn/ui theme (CSS variables)
        ├── lib/
        │   ├── api.js          # ALL backend calls, one file
        │   └── utils.js        # shadcn's cn() class-merge helper
        ├── hooks/
        │   └── useRepoStatus.js# polls repo status while in-progress
        ├── components/
        │   ├── ui/              # shadcn/ui primitives (button, card, ...)
        │   ├── AddRepoDialog.jsx
        │   ├── StatusBadge.jsx
        │   ├── AskPanel.jsx        # Week 3 UI: chat + citations
        │   ├── SymbolsPanel.jsx    # browse extracted symbols
        │   ├── DeadCodePanel.jsx   # Week 4 UI
        │   ├── ReviewPanel.jsx     # Week 4 UI
        │   └── FolderSummaryPanel.jsx # Week 4 UI
        └── pages/
            ├── RepoListPage.jsx
            └── RepoDetailPage.jsx
```

---

## API reference (backend)

Full interactive docs at `/docs` once running. Summary:

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness check |
| POST | `/repos` | Ingest a new repo by GitHub URL |
| GET | `/repos` | List all repos |
| GET | `/repos/{id}` | Get one repo's status |
| DELETE | `/repos/{id}` | Remove a repo and its indexed data |
| GET | `/repos/{id}/symbols` | List extracted symbols |
| GET | `/repos/{id}/files` | List files (lightweight) |
| GET | `/repos/{id}/folders` | List distinct folder paths |
| GET | `/repos/{id}/files/{file_id}` | File content + its symbols |
| POST | `/repos/{id}/embed` | Trigger embedding/indexing |
| POST | `/repos/{id}/query` | Raw vector retrieval, no LLM |
| POST | `/repos/{id}/ask` | Grounded Q&A with verified citations |
| GET | `/repos/{id}/dead-code` | Dead-code candidate report |
| POST | `/repos/{id}/files/{file_id}/review` | LLM review of one file |
| POST | `/repos/{id}/folders/summary` | Folder responsibility summary |

---

## Known limitations — read before scaling this beyond solo/small-team use

- **BackgroundTasks, not a real task queue.** Ingestion and embedding
  run as FastAPI `BackgroundTasks` — in-process, single-worker only. A
  server restart mid-ingestion loses that task silently (the repo just
  stays stuck in its last status). Fine for one person or a small team;
  swap for Celery + Redis before running this for many concurrent users.
- **BM25 index is process-local and in-memory** (`hybrid_search.py`). It
  rebuilds from Postgres on first query per repo per process, and does
  not survive a restart or stay consistent across multiple backend
  replicas. Call the cache invalidation path (`invalidate_bm25_cache`)
  after any re-ingestion — already wired into `DELETE /repos/{id}`, but
  worth knowing about if you add a "re-ingest" feature later.
- **Dead-code detection is a name-based heuristic**, not sound analysis
  — no import/scope resolution. Expect false positives for framework
  entry points, dynamically dispatched methods, and code called only
  from outside the ingested repo. The API response includes this caveat
  directly (`known_limitations` field) and the frontend surfaces it
  prominently — don't strip that out.
- **LLM review (`review.py`) is pattern-matching by a language model**,
  not real static analysis (no data-flow/taint tracking the way
  CodeQL/Semgrep perform). Treat findings as first-pass triage for a
  human reviewer.
- **Single uvicorn worker** (see backend Dockerfile comment) — this is
  intentional given the BackgroundTasks constraint above, not an
  oversight. Scale by moving to a real task queue first, then multiple
  workers.
- **No authentication.** This build has no login/auth layer at all —
  anyone who can reach the backend can ingest/query/delete any repo.
  Fine behind a private network or for solo use; add auth (e.g. an API
  key check in FastAPI middleware, or a proper OAuth flow) before
  exposing this publicly.
- **`VITE_API_BASE_URL` is baked in at frontend build time**, not
  runtime — see `frontend/Dockerfile`'s comments. If you deploy the
  backend at a different URL later, you must rebuild the frontend image,
  not just restart it.

## What's genuinely next

- Real task queue (Celery + Redis) for ingestion/embedding, enabling
  multi-worker scaling and surviving restarts.
- Authentication layer.
- Re-ingestion / staleness detection (repo HEAD moved since last ingest).
- Neo4j-based call-graph resolution for real (not name-heuristic)
  dead-code detection and "what breaks if I change this" queries — a
  genuine month-two project on its own.
- CodeQL/Semgrep integration alongside the LLM review pass for real
  static-analysis-backed findings.
