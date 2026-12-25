# Atlas

Atlas is a codebase exploration and question-answering project. It ingests a Git repository, extracts source-level symbols, indexes them for retrieval, and uses a language model to answer questions with citations tied to retrieved code.

The project explores a practical engineering problem: how to make answers about an unfamiliar codebase more useful than plain keyword search, while keeping generated explanations grounded in source material.

## Project status: ongoing

The core application workflow is implemented: repository ingestion, Tree-sitter symbol extraction, PostgreSQL persistence, embedding and Qdrant indexing, BM25 + vector retrieval fused with Reciprocal Rank Fusion, and citation-validated codebase Q&A. The API and frontend also include symbol browsing, re-ingestion, file review, folder summaries, heuristic dead-code candidates, and usage/cost views.

The project is still being actively hardened. Current work includes improving ingestion failure handling and task reliability, strengthening regression coverage, and validating provider and deployment paths. Atlas is an implemented engineering project, not a claim of a production-hardened or publicly deployed service.

## What it does

1. **Ingests a repository.** Clones a Git repository and discovers supported source files.
2. **Extracts code structure.** Uses Tree-sitter to identify functions, classes, methods, signatures, line ranges, and call-name references in Python, JavaScript, and TypeScript.
3. **Persists source metadata.** Stores repositories, files, symbols, and conversations in PostgreSQL.
4. **Builds a retrieval index.** Generates symbol-level embeddings and stores vectors in Qdrant. A BM25 index provides a lexical retrieval path.
5. **Retrieves and fuses candidates.** Combines vector and BM25 rankings with Reciprocal Rank Fusion (RRF).
6. **Generates grounded answers.** Sends retrieved context to a configured LLM and validates citation markers against the retrieved result set before returning the answer.

The backend also exposes repository re-ingestion, symbol browsing, heuristic caller/callee lookup, dead-code candidates, file review, folder summaries, usage metrics, and per-repository cost information.

## Architecture

```text
Git repository
     |
     v
Clone + source-file discovery
     |
     v
Tree-sitter parsing
     |
     +--------------------> PostgreSQL
     |                       repositories / files / symbols
     v
Symbol-level embedding
     |
     v
Qdrant vector index
     |
     +--------------------+
     |                    |
     v                    v
Vector retrieval       BM25 retrieval
     |                    |
     +---------+----------+
               |
               v
        Reciprocal Rank Fusion
               |
               v
       Retrieved code context
               |
               v
       LLM answer generation
               |
               v
       Citation ID validation
               |
               v
         API response
```

**Main components**

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | React, Vite, Tailwind, Radix UI | Repository dashboard and exploration views |
| API | FastAPI | Ingestion, search, Q&A, review, and metrics endpoints |
| Parsing | Tree-sitter | Language-aware symbol extraction |
| Relational storage | PostgreSQL, SQLAlchemy, Alembic | Repository, file, symbol, and conversation records |
| Vector retrieval | Qdrant | Embedding storage and nearest-neighbour search |
| Lexical retrieval | BM25 | Exact-term and identifier-oriented retrieval |
| Background work | FastAPI BackgroundTasks by default; optional Celery + Redis | Ingestion and embedding jobs |

## Retrieval and answer generation

Atlas uses two retrieval signals because they solve different problems:

- **Vector search** can retrieve conceptually related code even when the user's wording differs from identifiers in the source.
- **BM25** is useful for exact names, identifiers, and terms that embeddings may rank poorly.

The two ranked lists are fused with Reciprocal Rank Fusion. This combines rank positions rather than directly adding raw BM25 and vector scores, which are on different scales.

For answer generation, retrieved symbols are assigned citation identifiers. The generated answer's citation markers are checked against the identifiers actually supplied to the model. This prevents the application from accepting arbitrary citation IDs, although it does not prove that every generated statement is correct.

## Additional capabilities

- **Symbol browsing:** paginated symbol listing, file inspection, and heuristic caller/callee lookup.
- **Re-ingestion:** refreshes a repository's indexed source after its upstream code changes.
- **Dead-code candidates:** name-based heuristic that compares extracted call names with known symbols.
- **File review and folder summaries:** LLM-generated review notes and summaries based on selected source context.
- **Query decomposition:** optionally turns a complex question into smaller retrieval queries.
- **Usage and cost visibility:** exposes aggregate metrics and per-repository usage/cost information.

Some of these are deliberately lightweight. Caller/callee relationships are based on extracted names rather than full language-aware resolution. Dead-code results are candidates for human review, not static-analysis proof. The current reranker is a pass-through/truncation integration point, not a cross-encoder model.

## Run with Docker Compose

### Requirements

- Docker and Docker Compose
- An OpenAI API key for embeddings and/or generation
- An Anthropic API key if using Claude for generation, review, or summaries

### Start the stack

```bash
git clone https://github.com/G0dV0id/atlas.git
cd atlas

cp .env.example .env
```

Add the provider keys you intend to use to `.env`, then start the services:

```bash
docker compose up --build
```

The default Compose setup starts PostgreSQL, Qdrant, Redis, the FastAPI backend, and the frontend.

- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- Interactive API documentation: http://localhost:8000/docs
- Qdrant dashboard: http://localhost:6333/dashboard

The default Compose configuration uses the in-process FastAPI background-task path. Redis is available in the stack, but the default configuration does not enable Celery.

### Local development

For local backend development, start the data services:

```bash
docker compose up postgres qdrant -d
```

Then install the backend dependencies and run the API:

```bash
cd backend
python -m venv .venv
```

Activate the environment, then:

```bash
pip install -r requirements.txt
cp .env.example .env
uvicorn app.api:app --reload
```

In a second terminal, install and run the frontend:

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

The local Vite frontend uses port 5173 by default. Configure `VITE_API_BASE_URL` and `ATLAS_CORS_ORIGINS` to match the backend address.

### Provider configuration

The backend supports OpenAI-compatible embedding/generation clients, Google Gemini through its OpenAI-compatible endpoint, Anthropic for Claude generation, and a mock-provider mode for offline tests. Provider selection is controlled through environment variables; see the root and backend `.env.example` files.

The root Docker Compose file currently passes the OpenAI and Anthropic keys into the backend. For Gemini configuration, use the backend's local environment or extend the Compose environment mapping before running it in containers.

## API overview

The main API routes include:

| Method | Route | Purpose |
|---|---|---|
| POST | `/repos` | Start repository ingestion |
| GET | `/repos` | List ingested repositories |
| GET | `/repos/{repo_id}` | Get repository status |
| DELETE | `/repos/{repo_id}` | Delete repository data |
| POST | `/repos/{repo_id}/reingest` | Re-ingest the repository |
| GET | `/repos/{repo_id}/symbols` | Browse extracted symbols |
| GET | `/repos/{repo_id}/symbols/{symbol_id}/callers` | Find heuristic callers |
| GET | `/repos/{repo_id}/symbols/{symbol_id}/callees` | Find heuristic callees |
| GET | `/repos/{repo_id}/files` | List source files |
| GET | `/repos/{repo_id}/files/{file_id}` | Inspect a source file |
| POST | `/repos/{repo_id}/embed` | Start embedding/indexing |
| POST | `/repos/{repo_id}/query` | Retrieve relevant code without answer generation |
| POST | `/repos/{repo_id}/ask` | Ask a question with retrieved context |
| GET | `/repos/{repo_id}/dead-code` | List dead-code candidates |
| POST | `/repos/{repo_id}/files/{file_id}/review` | Generate a file review |
| POST | `/repos/{repo_id}/folders/summary` | Summarise a folder |
| GET | `/metrics` | Inspect application usage metrics |
| GET | `/repos/{repo_id}/costs` | Inspect repository usage/cost data |

## Authentication and deployment notes

- API-key authentication is optional in the current configuration. Set `ATLAS_API_KEYS` to a comma-separated list of secrets to require a Bearer token or `X-API-Key` header on protected routes. If no keys are configured, authentication is disabled.
- The default development path uses FastAPI BackgroundTasks. The production Compose override enables Celery with Redis and starts a worker service.
- Do not expose an instance publicly with authentication disabled. Configure secrets, CORS, database credentials, and deployment networking for the environment where it will run.

## Known limitations

- Symbol caller/callee relationships are name-based heuristics; they do not resolve imports, aliases, scopes, or dynamic dispatch.
- Dead-code detection can produce false positives for framework entry points, dynamic calls, and code invoked externally.
- The current reranker does not perform model-based re-scoring.
- The default in-process background-task path is not durable across process restarts. The optional Celery path is intended for deployments that need worker processes.
- LLM output can still contain incorrect explanations. Citation-ID validation checks that citations refer to retrieved context; it does not guarantee factual correctness.
- Live provider calls require valid credentials and can incur API costs.

## Technical notes

The backend's conceptual reference is in [backend/README_THEORY.md](backend/README_THEORY.md). It explains AST-based chunking, embeddings, cosine similarity, HNSW, BM25, RRF, and citation validation in more detail.

Atlas is an evolving engineering project. Its architecture and individual features are implemented to explore code retrieval and grounded generation; it should not be described as a hardened, production-ready service.
