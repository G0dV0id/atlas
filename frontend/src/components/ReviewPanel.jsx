import { useState, useEffect, useCallback } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { Search, ShieldAlert, Info, AlertTriangle } from "lucide-react";
import { listRepoFiles, reviewFile, ApiError } from "@/lib/api";
import { ExportButton } from "@/components/ExportButton";

const SEVERITY_VARIANT = {
  high: "destructive",
  medium: "warning",
  low: "secondary",
};

function FindingCard({ finding }) {
  return (
    <Card>
      <CardContent className="p-3 space-y-1.5">
        <div className="flex items-center gap-2 flex-wrap">
          <Badge variant={SEVERITY_VARIANT[finding.severity] || "outline"}>
            {finding.severity}
          </Badge>
          <Badge variant="outline">{finding.category.replace(/_/g, " ")}</Badge>
          <span className="text-sm font-medium atlas-code">
            {finding.symbol_name}:{finding.line}
          </span>
        </div>
        <p className="text-sm text-muted-foreground">{finding.description}</p>
      </CardContent>
    </Card>
  );
}

export function ReviewPanel({ repoId }) {
  const [files, setFiles] = useState([]);
  const [filterText, setFilterText] = useState("");
  const [selectedFileId, setSelectedFileId] = useState(null);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    listRepoFiles(repoId).then(setFiles).catch(() => {});
  }, [repoId]);

  const filteredFiles = files.filter((f) =>
    f.path.toLowerCase().includes(filterText.toLowerCase())
  );

  const handleReview = useCallback(async (fileId) => {
    setSelectedFileId(fileId);
    setResult(null);
    setLoading(true);
    setError(null);
    try {
      const data = await reviewFile(repoId, fileId);
      setResult(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to review file.");
    } finally {
      setLoading(false);
    }
  }, [repoId]);

  return (
    <div className="grid gap-4 md:grid-cols-[280px_1fr]">
      <div className="space-y-2">
        <div className="relative">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <input
            className="w-full h-9 rounded-md border border-input bg-transparent pl-8 pr-3 text-sm shadow-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            placeholder="Filter files…"
            value={filterText}
            onChange={(e) => setFilterText(e.target.value)}
          />
        </div>
        <div className="border rounded-md max-h-[500px] overflow-y-auto">
          {filteredFiles.map((f) => (
            <button
              key={f.id}
              onClick={() => handleReview(f.id)}
              className={`w-full text-left px-3 py-2 text-sm atlas-code truncate hover:bg-accent transition-colors border-b last:border-b-0 ${
                selectedFileId === f.id ? "bg-accent" : ""
              }`}
            >
              {f.path}
            </button>
          ))}
          {filteredFiles.length === 0 && (
            <p className="text-sm text-muted-foreground p-3">No files match.</p>
          )}
        </div>
      </div>

      <div className="space-y-3 min-h-[200px]">
        {!selectedFileId && (
          <div className="flex flex-col items-center justify-center h-full py-16 text-center text-muted-foreground">
            <ShieldAlert className="h-8 w-8 mb-2" />
            <p className="text-sm">Select a file to run an LLM-assisted review pass.</p>
          </div>
        )}

        {loading && (
          <div className="space-y-2">
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-16 w-full" />
          </div>
        )}

        {error && (
          <Alert variant="destructive">
            <AlertTriangle className="h-4 w-4" />
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}

        {result && (
          <>
            <div className="flex items-center justify-between">
              <Alert className="flex-1">
                <Info className="h-4 w-4" />
                <AlertTitle>{result.file_path}</AlertTitle>
                <AlertDescription>{result.disclaimer}</AlertDescription>
              </Alert>
            </div>
            <div className="flex justify-end">
              <ExportButton
                data={result}
                filename={`review-${result.file_path.replace(/[/\\?%*:|"<>]/g, "-")}.json`}
                label="Export Review"
              />
            </div>

            {result.findings.length === 0 ? (
              <p className="text-sm text-muted-foreground py-8 text-center">
                No issues flagged in this file.
              </p>
            ) : (
              <div className="space-y-2">
                {result.findings.map((f, i) => (
                  <FindingCard key={i} finding={f} />
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
