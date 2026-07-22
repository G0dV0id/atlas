import { useState, useEffect, useCallback } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { Folder, FolderOpen, AlertTriangle } from "lucide-react";
import { listRepoFolders, summarizeFolder, ApiError } from "@/lib/api";

/**
 * Folder-level summarization UI. Reuses the same retrieval-then-generate
 * pattern from AskPanel at a coarser grain (see backend/app/summarize.py
 * for why this is deliberately NOT new retrieval infrastructure).
 */
export function FolderSummaryPanel({ repoId }) {
  const [folders, setFolders] = useState([]);
  const [selectedFolder, setSelectedFolder] = useState(null);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    listRepoFolders(repoId)
      .then((data) => setFolders(data.folders))
      .catch(() => {});
  }, [repoId]);

  const handleSummarize = useCallback(async (folderPath) => {
    setSelectedFolder(folderPath);
    setResult(null);
    setLoading(true);
    setError(null);
    try {
      const data = await summarizeFolder(repoId, folderPath);
      setResult(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to summarize folder.");
    } finally {
      setLoading(false);
    }
  }, [repoId]);

  return (
    <div className="grid gap-4 md:grid-cols-[260px_1fr]">
      <div className="border rounded-md max-h-[500px] overflow-y-auto">
        {folders.map((folder) => (
          <button
            key={folder}
            onClick={() => handleSummarize(folder)}
            className={`w-full text-left px-3 py-2 text-sm atlas-code truncate hover:bg-accent transition-colors border-b last:border-b-0 flex items-center gap-2 ${
              selectedFolder === folder ? "bg-accent" : ""
            }`}
          >
            {selectedFolder === folder ? (
              <FolderOpen className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
            ) : (
              <Folder className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
            )}
            {folder}
          </button>
        ))}
        {folders.length === 0 && (
          <p className="text-sm text-muted-foreground p-3">No folders found.</p>
        )}
      </div>

      <div className="space-y-3 min-h-[200px]">
        {!selectedFolder && (
          <div className="flex flex-col items-center justify-center h-full py-16 text-center text-muted-foreground">
            <Folder className="h-8 w-8 mb-2" />
            <p className="text-sm">Select a folder to generate a responsibility summary.</p>
          </div>
        )}

        {loading && (
          <div className="space-y-2">
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-2/3" />
          </div>
        )}

        {error && (
          <Alert variant="destructive">
            <AlertTriangle className="h-4 w-4" />
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}

        {result && (
          <Card>
            <CardContent className="p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-medium atlas-code text-sm">{result.folder_path}</span>
                <div className="flex gap-1.5">
                  <Badge variant="outline">{result.files_covered} files</Badge>
                  <Badge variant="outline">{result.symbols_covered} symbols</Badge>
                </div>
              </div>
              <p className="text-sm leading-relaxed">{result.summary}</p>
              {result.truncated && (
                <p className="text-xs text-amber-600">
                  Note: this folder has more symbols than fit in one summary
                  pass — the summary is based on an evenly-sampled subset.
                </p>
              )}
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
