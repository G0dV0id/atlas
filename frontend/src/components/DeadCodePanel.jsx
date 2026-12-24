import { useState, useEffect, useCallback } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { Info, FileCode, RefreshCw, AlertTriangle } from "lucide-react";
import { getDeadCodeReport, ApiError } from "@/lib/api";
import { ExportButton } from "@/components/ExportButton";

/**
 * Renders the Week 4 dead-code heuristic report.
 *
 * The `known_limitations` text returned by the backend (see
 * backend/app/dead_code.py) is surfaced prominently here, not buried —
 * this is a deliberate design choice carried over from the API: a
 * name-based heuristic report should never be presented with the same
 * visual confidence as a verified fact. Candidates are things for a
 * human to review, not a to-delete list.
 */
export function DeadCodePanel({ repoId }) {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const fetchReport = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getDeadCodeReport(repoId);
      setReport(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load dead-code report.");
    } finally {
      setLoading(false);
    }
  }, [repoId]);

  useEffect(() => {
    fetchReport();
  }, [fetchReport]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted-foreground">
          {report ? `${report.total_symbols_analyzed} symbols analyzed` : "Loading…"}
        </p>
        <div className="flex items-center gap-2">
          {report && (
            <ExportButton
              data={report}
              filename={`dead-code-repo-${repoId}.json`}
              label="Export Findings"
            />
          )}
          <Button variant="outline" size="sm" onClick={fetchReport} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>
      </div>

      {report && (
        <Alert variant="warning">
          <Info className="h-4 w-4" />
          <AlertTitle>This is a heuristic, not ground truth</AlertTitle>
          <AlertDescription>{report.known_limitations}</AlertDescription>
        </Alert>
      )}

      {error && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {loading && !report && (
        <div className="space-y-2">
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </div>
      )}

      {report && report.candidates.length === 0 && (
        <p className="text-sm text-muted-foreground py-8 text-center">
          No dead-code candidates found.
        </p>
      )}

      <div className="space-y-2">
        {report?.candidates.map((c) => (
          <Card key={c.symbol_id}>
            <CardContent className="p-3 flex items-center justify-between gap-3">
              <div className="flex items-center gap-2 min-w-0">
                <FileCode className="h-4 w-4 shrink-0 text-muted-foreground" />
                <div className="min-w-0">
                  <span className="font-medium text-sm">
                    {c.parent_class ? `${c.parent_class}.` : ""}
                    {c.name}
                  </span>
                  <p className="text-xs text-muted-foreground atlas-code truncate">
                    {c.file_path}:{c.start_line}
                  </p>
                </div>
              </div>
              <Badge variant="outline" className="shrink-0">{c.symbol_type}</Badge>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
