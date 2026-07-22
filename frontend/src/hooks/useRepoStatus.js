import { useState, useEffect, useRef, useCallback } from "react";
import { getRepo } from "@/lib/api";

// Statuses set by the backend pipelines (see backend/app/models.py's Repo
// docstring for the full state machine: pending -> cloning -> parsing ->
// ready -> embedding -> indexed, or failed at any stage).
const IN_PROGRESS_STATUSES = new Set(["pending", "cloning", "parsing", "embedding"]);

/**
 * Polls GET /repos/{id} every `intervalMs` while the repo is in an
 * in-progress status, and stops polling once it reaches a terminal
 * status (ready, indexed, failed) — or once the component unmounts.
 *
 * Why polling instead of websockets/SSE: the backend's ingestion and
 * embedding pipelines run as FastAPI BackgroundTasks (see
 * backend/app/api.py's module docstring) with no built-in push
 * mechanism. Polling a lightweight GET endpoint every few seconds is
 * simple, debuggable, and entirely sufficient for a dashboard used by
 * one person or a small team — a reasonable scope boundary for this
 * build, not an oversight. Revisit if you need real-time updates across
 * many concurrent users.
 */
export function useRepoStatus(repoId, intervalMs = 2500) {
  const [repo, setRepo] = useState(null);
  const [error, setError] = useState(null);
  const intervalRef = useRef(null);

  const fetchOnce = useCallback(async () => {
    if (repoId == null) return;
    try {
      const data = await getRepo(repoId);
      setRepo(data);
      setError(null);
      return data;
    } catch (err) {
      setError(err);
      return null;
    }
  }, [repoId]);

  useEffect(() => {
    if (repoId == null) return undefined;

    fetchOnce();

    intervalRef.current = setInterval(async () => {
      const data = await fetchOnce();
      if (data && !IN_PROGRESS_STATUSES.has(data.status)) {
        clearInterval(intervalRef.current);
      }
    }, intervalMs);

    return () => clearInterval(intervalRef.current);
  }, [repoId, intervalMs, fetchOnce]);

  return { repo, error, refetch: fetchOnce, isInProgress: repo ? IN_PROGRESS_STATUSES.has(repo.status) : false };
}
