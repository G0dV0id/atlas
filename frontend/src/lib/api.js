/**
 * Atlas API client.
 *
 * Every function here maps 1:1 to an endpoint in backend/app/api.py —
 * check that file's docstrings for what each endpoint actually does and
 * why. This module's only job is HTTP plumbing (base URL, JSON
 * encoding/decoding, error normalization) so that components never
 * construct fetch() calls directly. That separation matters
 * practically: if the backend's base path or auth scheme changes, there
 * is exactly one file to update.
 *
 * VITE_API_BASE_URL is read at build time by Vite (see vite.config.js /
 * .env files) — see the README for how this is set differently for
 * local dev (http://localhost:8000) vs the Docker Compose setup (which
 * uses the backend service's container-network hostname).
 */

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

class ApiError extends Error {
  constructor(status, detail) {
    super(detail || `Request failed with status ${status}`);
    this.status = status;
    this.detail = detail;
  }
}

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
    ...options,
  });

  if (!response.ok) {
    // FastAPI's HTTPException responses have a {"detail": "..."} shape
    // — surface that message specifically rather than a generic
    // "request failed," since the detail usually explains exactly what
    // went wrong (e.g. "Repo must be indexed before asking questions
    // (currently: parsing)"), which is directly actionable for the user.
    let detail;
    try {
      const body = await response.json();
      detail = body.message || body.detail;
    } catch {
      detail = response.statusText;
    }
    throw new ApiError(response.status, detail);
  }

  if (response.status === 204) {
    return null; // DELETE endpoints return no content
  }

  return response.json();
}

// --- Week 1: repos, ingestion, symbols, files -----------------------------

export function listRepos() {
  return request("/repos");
}

export function getRepo(repoId) {
  return request(`/repos/${repoId}`);
}

export function createRepo(githubUrl) {
  return request("/repos", {
    method: "POST",
    body: JSON.stringify({ github_url: githubUrl }),
  });
}

export function deleteRepo(repoId) {
  return request(`/repos/${repoId}`, { method: "DELETE" });
}

export function reingestRepo(repoId) {
  return request(`/repos/${repoId}/reingest`, { method: "POST" });
}

export function listRepoSymbols(repoId, symbolType = null) {
  const query = symbolType ? `?symbol_type=${encodeURIComponent(symbolType)}` : "";
  return request(`/repos/${repoId}/symbols${query}`);
}

export function listRepoFiles(repoId) {
  return request(`/repos/${repoId}/files`);
}

export function listRepoFolders(repoId) {
  return request(`/repos/${repoId}/folders`);
}

export function getFileDetail(repoId, fileId) {
  return request(`/repos/${repoId}/files/${fileId}`);
}

// --- Week 2: embedding + raw retrieval ------------------------------------

export function triggerEmbedding(repoId) {
  return request(`/repos/${repoId}/embed`, { method: "POST" });
}

export function queryRepo(repoId, question, topK = 10) {
  return request(`/repos/${repoId}/query`, {
    method: "POST",
    body: JSON.stringify({ question, top_k: topK }),
  });
}

// --- Week 3: grounded ask with citations ----------------------------------

export function askRepo(repoId, question, topK = 8, conversationId = null) {
  return request(`/repos/${repoId}/ask`, {
    method: "POST",
    body: JSON.stringify({ question, top_k: topK, conversation_id: conversationId }),
  });
}

// --- Week 4: dead code, review, folder summaries --------------------------

export function getDeadCodeReport(repoId) {
  return request(`/repos/${repoId}/dead-code`);
}

export function reviewFile(repoId, fileId) {
  return request(`/repos/${repoId}/files/${fileId}/review`, { method: "POST" });
}

export function summarizeFolder(repoId, folderPath) {
  return request(`/repos/${repoId}/folders/summary`, {
    method: "POST",
    body: JSON.stringify({ folder_path: folderPath }),
  });
}

// --- Phase 5: analytics & cost tracking -----------------------------------

export function getMetrics() {
  return request("/metrics");
}

export function getRepoCosts(repoId) {
  return request(`/repos/${repoId}/costs`);
}

// --- Phase 4: symbol graph (callers/callees) -------------------------------

export function getSymbolCallers(repoId, symbolId) {
  return request(`/repos/${repoId}/symbols/${symbolId}/callers`);
}

export function getSymbolCallees(repoId, symbolId) {
  return request(`/repos/${repoId}/symbols/${symbolId}/callees`);
}

export { ApiError };
