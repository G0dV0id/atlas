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
import { useRepoStatus } from "@/hooks/useRepoStatus";
import { triggerEmbedding, deleteRepo, ApiError } from "@/lib/api";
import { ArrowLeft, Zap, Trash2, AlertTriangle, Loader2 } from "lucide-react";

export function RepoDetailPage() {
  const { repoId } = useParams();
  const navigate = useNavigate();
  const { repo, error: statusError } = useRepoStatus(repoId);
  const [embedding, setEmbedding] = useState(false);
  const [embedError, setEmbedError] = useState(null);
  const [deleting, setDeleting] = useState(false);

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
    <div className="container max-w-5xl py-10">
      <Link to="/" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground mb-4">
        <ArrowLeft className="h-3.5 w-3.5" />
        All repos
      </Link>

      <div className="flex items-start justify-between mb-6">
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

        <div className="flex gap-2 shrink-0">
          {canEmbed && (
            <Button onClick={handleEmbed} disabled={embedding}>
              {embedding ? <Loader2 className="h-4 w-4 animate-spin" /> : <Zap className="h-4 w-4" />}
              Embed repo
            </Button>
          )}
          <Button variant="outline" size="icon" onClick={handleDelete} disabled={deleting}>
            <Trash2 className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {embedError && (
        <Alert variant="destructive" className="mb-6">
          <AlertDescription>{embedError}</AlertDescription>
        </Alert>
      )}

      {repo?.status === "failed" && (
        <Alert variant="destructive" className="mb-6">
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
        <Alert className="mb-6">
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

      <Tabs defaultValue="ask">
        <TabsList>
          <TabsTrigger value="ask" disabled={!isIndexed}>Ask</TabsTrigger>
          <TabsTrigger value="symbols">Symbols</TabsTrigger>
          <TabsTrigger value="dead-code">Dead code</TabsTrigger>
          <TabsTrigger value="review">Review</TabsTrigger>
          <TabsTrigger value="folders">Folder summaries</TabsTrigger>
        </TabsList>

        <TabsContent value="ask">
          {isIndexed ? (
            <AskPanel repoId={repoId} />
          ) : (
            <p className="text-sm text-muted-foreground py-8 text-center">
              Embed this repo first to ask questions.
            </p>
          )}
        </TabsContent>

        <TabsContent value="symbols">
          <SymbolsPanel repoId={repoId} />
        </TabsContent>

        <TabsContent value="dead-code">
          <DeadCodePanel repoId={repoId} />
        </TabsContent>

        <TabsContent value="review">
          <ReviewPanel repoId={repoId} />
        </TabsContent>

        <TabsContent value="folders">
          <FolderSummaryPanel repoId={repoId} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
