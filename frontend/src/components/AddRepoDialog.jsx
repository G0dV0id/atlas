import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Plus, Loader2 } from "lucide-react";
import { createRepo, ApiError } from "@/lib/api";

export function AddRepoDialog({ onRepoCreated }) {
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const navigate = useNavigate();

  async function handleSubmit(e) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);

    try {
      const repo = await createRepo(url.trim());
      setOpen(false);
      setUrl("");
      onRepoCreated?.(repo);
      // Navigate straight to the new repo's detail page so the person
      // can watch it move through cloning -> parsing -> ready without
      // an extra click back through the list.
      navigate(`/repos/${repo.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to create repo. Is the backend running?");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <Plus className="h-4 w-4" />
          Ingest repo
        </Button>
      </DialogTrigger>
      <DialogContent>
        <form onSubmit={handleSubmit}>
          <DialogHeader>
            <DialogTitle>Ingest a GitHub repository</DialogTitle>
            <DialogDescription>
              Atlas will clone the repo, parse Python and TypeScript/JavaScript
              source into an AST-derived symbol index, and prepare it for
              embedding. This can take anywhere from seconds to a few
              minutes depending on repo size.
            </DialogDescription>
          </DialogHeader>

          <div className="py-4">
            <Input
              placeholder="https://github.com/owner/repo"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              required
              autoFocus
            />
          </div>

          {error && (
            <Alert variant="destructive" className="mb-4">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}

          <DialogFooter>
            <Button type="submit" disabled={submitting || !url.trim()}>
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              {submitting ? "Starting ingestion…" : "Ingest"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
