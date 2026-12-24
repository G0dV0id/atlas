import { useState } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { StatusBadge } from "@/components/StatusBadge";
import { AskPanel } from "@/components/AskPanel";
import { DeadCodePanel } from "@/components/DeadCodePanel";
import { ReviewPanel } from "@/components/ReviewPanel";
import { FolderSummaryPanel } from "@/components/FolderSummaryPanel";
import { SymbolsPanel } from "@/components/SymbolsPanel";
import { RepoStats } from "@/components/RepoStats";
import { SearchBar } from "@/components/SearchBar";
import { DependencyGraph } from "@/components/DependencyGraph";
import { CostPanel } from "@/components/CostPanel";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { ExportButton } from "@/components/ExportButton";
import { useRepoStatus } from "@/hooks/useRepoStatus";
import { triggerEmbedding, deleteRepo, reingestRepo, ApiError } from "@/lib/api";
import { ArrowLeft, Zap, Trash2, AlertTriangle, Loader2, RefreshCw } from "lucide-react";

export function RepoDetailPage() {
  const { repoId } = useParams();
  const navigate = useNavigate();
  const { repo, error: statusError } = useRepoStatus(repoId);
  const [embedding, setEmbedding] = useState(false);
  const [embedError, setEmbedError] = useState(null);
  const [reingesting, setReingesting] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [selectedGraphSymbol, setSelectedGraphSymbol] = useState(null);

  async function handleReingest() {
    if (!confirm(`Re-ingest ${repo?.url}? This will re-clone and re-parse the repository.`)) return;
    setReingesting(true);
    setEmbedError(null);
    try {
      await reingestRepo(repoId);
    } catch (err) {
      setEmbedError(err instanceof ApiError ? err.detail : "Failed to trigger re-ingestion.");
    } finally {
      setReingesting(false);
    }
  }

  async function handleEmbed() {
    setEmbedding(true);
    setEmbedError(null);
    try {
      await triggerEmbedding(repoId);
    } catch (err) {
      setEmbedError(err instanceof ApiError ? err.detail : "Failed to start embedding.");
    } finally {
      setEmbedding(false);
    }
  }

  async function handleDelete() {
    if (!confirm(`Delete ${repo?.url}? This removes all indexed data.`)) return;
    setDeleting(true);
    try {
      await deleteRepo(repoId);
      navigate("/");
    } catch {
      setDeleting(false);
    }
  }

  if (statusError && !repo) {
    return (
      <div className="container max-w-4xl py-10">
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Repo not found</AlertTitle>
          <AlertDescription>
            {statusError instanceof ApiError ? statusError.detail : "Could not load this repo."}
          </AlertDescription>
        </Alert>
      </div>
    );
  }

  const isIndexed = repo?.status === "indexed";
  const canEmbed = repo?.status === "ready";

  return (
    <div className="container max-w-5xl py-10 space-y-6">
      <Link to="/" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="h-3.5 w-3.5" />
        All repos
      </Link>

      <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold atlas-code break-all">{repo?.url}</h1>
          <div className="flex items-center gap-2 mt-2">
            {repo && <StatusBadge status={repo.status} />}
            {repo?.commit_sha && (
              <span className="text-xs text-muted-foreground atlas-code">
                @ {repo.commit_sha.slice(0, 7)}
              </span>
            )}
          </div>
        </div>

        <div className="flex items-center gap-3 w-full md:w-auto justify-between md:justify-end">
          <SearchBar repoId={repoId} onSelectSymbol={(sym) => setSelectedGraphSymbol(sym)} />
          <div className="flex gap-2 shrink-0">
            {canEmbed && (
              <Button onClick={handleEmbed} disabled={embedding}>
                {embedding ? <Loader2 className="h-4 w-4 animate-spin" /> : <Zap className="h-4 w-4" />}
                Embed repo
              </Button>
            )}
            {repo && (
              <Button
                variant="outline"
                onClick={handleReingest}
                disabled={reingesting || repo.status === "cloning" || repo.status === "parsing"}
                title="Re-clone and re-parse repository"
              >
                {reingesting ? <Loader2 className="h-4 w-4 animate-spin mr-1" /> : <RefreshCw className="h-4 w-4 mr-1" />}
                Re-ingest
              </Button>
            )}
            {repo && (
              <ExportButton
                data={repo}
                filename={`repo-${repoId}-details.json`}
                label="Export Details"
              />
            )}
            <Button variant="outline" size="icon" onClick={handleDelete} disabled={deleting}>
              <Trash2 className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </div>

      {embedError && (
        <Alert variant="destructive">
          <AlertDescription>{embedError}</AlertDescription>
        </Alert>
      )}

      {repo?.status === "failed" && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Ingestion or embedding failed</AlertTitle>
          <AlertDescription>
            Check the backend logs for details. Common causes: an
            unreachable or private repository URL, or a missing/invalid
            API key for the embedding or generation provider.
          </AlertDescription>
        </Alert>
      )}

      {!isIndexed && repo?.status !== "failed" && (
        <Alert>
          <AlertTitle>
            {repo?.status === "ready" ? "Ready to embed" : "In progress"}
          </AlertTitle>
          <AlertDescription>
            {repo?.status === "ready"
              ? "Parsing is complete. Click \"Embed repo\" above to build the search index before asking questions."
              : "This repo is still being cloned and parsed. This page updates automatically."}
          </AlertDescription>
        </Alert>
      )}

      {/* High-level stats summary */}
      <RepoStats repoId={repoId} />

      <Tabs defaultValue="ask">
        <TabsList className="flex flex-wrap h-auto gap-1">
          <TabsTrigger value="ask" disabled={!isIndexed}>Ask</TabsTrigger>
          <TabsTrigger value="symbols">Symbols</TabsTrigger>
          <TabsTrigger value="graph">Call Graph</TabsTrigger>
          <TabsTrigger value="dead-code">Dead code</TabsTrigger>
          <TabsTrigger value="review">Review</TabsTrigger>
          <TabsTrigger value="folders">Folder summaries</TabsTrigger>
          <TabsTrigger value="costs">Costs & Usage</TabsTrigger>
        </TabsList>

        <TabsContent value="ask">
          <ErrorBoundary>
            {isIndexed ? (
              <AskPanel repoId={repoId} />
            ) : (
              <p className="text-sm text-muted-foreground py-8 text-center">
                Embed this repo first to ask questions.
              </p>
            )}
          </ErrorBoundary>
        </TabsContent>

        <TabsContent value="symbols">
          <ErrorBoundary>
            <SymbolsPanel repoId={repoId} />
          </ErrorBoundary>
        </TabsContent>

        <TabsContent value="graph">
          <ErrorBoundary>
            <DependencyGraph repoId={repoId} symbol={selectedGraphSymbol} />
          </ErrorBoundary>
        </TabsContent>

        <TabsContent value="dead-code">
          <ErrorBoundary>
            <DeadCodePanel repoId={repoId} />
          </ErrorBoundary>
        </TabsContent>

        <TabsContent value="review">
          <ErrorBoundary>
            <ReviewPanel repoId={repoId} />
          </ErrorBoundary>
        </TabsContent>

        <TabsContent value="folders">
          <ErrorBoundary>
            <FolderSummaryPanel repoId={repoId} />
          </ErrorBoundary>
        </TabsContent>

        <TabsContent value="costs">
          <ErrorBoundary>
            <CostPanel repoId={repoId} />
          </ErrorBoundary>
        </TabsContent>
      </Tabs>
    </div>
  );
}
