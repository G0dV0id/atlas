import { useState, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { AddRepoDialog } from "@/components/AddRepoDialog";
import { StatusBadge } from "@/components/StatusBadge";
import { listRepos, ApiError } from "@/lib/api";
import { GitBranch, AlertTriangle } from "lucide-react";

export function RepoListPage() {
  const [repos, setRepos] = useState(null);
  const [error, setError] = useState(null);

  const fetchRepos = useCallback(async () => {
    try {
      const data = await listRepos();
      setRepos(data);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not reach the Atlas backend.");
    }
  }, []);

  useEffect(() => {
    fetchRepos();
    // Light polling on the list view too — repos mid-ingestion elsewhere
    // in the dashboard should visibly progress here without a manual
    // refresh. A longer interval than the single-repo status poll
    // (useRepoStatus.js) since this view doesn't need second-by-second
    // precision.
    const interval = setInterval(fetchRepos, 5000);
    return () => clearInterval(interval);
  }, [fetchRepos]);

  return (
    <div className="container max-w-4xl py-10">
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Atlas</h1>
          <p className="text-muted-foreground mt-1">
            AI-powered codebase Q&A with citation-grounded answers.
          </p>
        </div>
        <AddRepoDialog onRepoCreated={fetchRepos} />
      </div>

      {error && (
        <Alert variant="destructive" className="mb-6">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Couldn't load repos</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {repos === null && !error && (
        <div className="space-y-3">
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-20 w-full" />
        </div>
      )}

      {repos !== null && repos.length === 0 && (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-16 text-center">
            <GitBranch className="h-10 w-10 text-muted-foreground mb-4" />
            <p className="font-medium">No repos ingested yet</p>
            <p className="text-sm text-muted-foreground mt-1">
              Ingest a GitHub repository to start asking questions about it.
            </p>
          </CardContent>
        </Card>
      )}

      <div className="space-y-3">
        {repos?.map((repo) => (
          <Link key={repo.id} to={`/repos/${repo.id}`}>
            <Card className="hover:border-primary/50 transition-colors cursor-pointer">
              <CardHeader className="flex flex-row items-center justify-between space-y-0">
                <div>
                  <CardTitle className="text-base font-medium">{repo.url}</CardTitle>
                  <CardDescription>
                    {repo.commit_sha ? `@ ${repo.commit_sha.slice(0, 7)}` : "Not yet cloned"}
                  </CardDescription>
                </div>
                <StatusBadge status={repo.status} />
              </CardHeader>
            </Card>
          </Link>
        ))}
      </div>
    </div>
  );
}
