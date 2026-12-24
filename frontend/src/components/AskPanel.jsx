import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { CodeViewer } from "@/components/CodeViewer";
import { Send, FileCode, AlertTriangle, ExternalLink } from "lucide-react";
import { askRepo, listRepoFiles, getFileDetail, ApiError } from "@/lib/api";

/**
 * Renders answer text with inline [N] citation markers replaced by
 * small superscript-style badges.
 */
function AnswerText({ text, citations, onSelectCitation }) {
  const citationByMarker = new Map(citations.map((c) => [c.marker, c]));
  const parts = text.split(/(\[\d+\])/g);

  return (
    <p className="leading-relaxed whitespace-pre-wrap">
      {parts.map((part, i) => {
        const match = part.match(/^\[(\d+)\]$/);
        if (match) {
          const marker = Number(match[1]);
          const citation = citationByMarker.get(marker);
          if (citation) {
            return (
              <sup key={i} className="mx-0.5">
                <Badge
                  variant="secondary"
                  onClick={() => onSelectCitation && onSelectCitation(citation)}
                  className="cursor-pointer hover:bg-primary hover:text-primary-foreground transition-colors"
                >
                  {marker}
                </Badge>
              </sup>
            );
          }
        }
        return <span key={i}>{part}</span>;
      })}
    </p>
  );
}

function CitationCard({ citation, onSelect }) {
  return (
    <Card
      onClick={() => onSelect && onSelect(citation)}
      className="bg-muted/40 hover:bg-muted/70 hover:border-primary/40 cursor-pointer transition-all"
    >
      <CardContent className="p-3 flex items-start gap-3">
        <Badge className="mt-0.5 shrink-0">{citation.marker}</Badge>
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-1 text-sm font-medium">
            <div className="flex items-center gap-1.5 truncate">
              <FileCode className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
              <span className="truncate">{citation.name}</span>
            </div>
            <ExternalLink className="h-3 w-3 text-muted-foreground shrink-0 opacity-60" />
          </div>
          <p className="text-xs text-muted-foreground atlas-code mt-0.5 truncate">
            {citation.file_path}:{citation.start_line}-{citation.end_line}
          </p>
        </div>
      </CardContent>
    </Card>
  );
}

export function AskPanel({ repoId }) {
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState([]); // [{question, answer, citations, unverified, chunksRetrieved}]
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [conversationId, setConversationId] = useState(null);

  // Citation code inspection modal state
  const [selectedCitation, setSelectedCitation] = useState(null);
  const [fileDetail, setFileDetail] = useState(null);
  const [loadingFile, setLoadingFile] = useState(false);

  async function handleAsk(e) {
    e.preventDefault();
    if (!question.trim() || loading) return;

    setLoading(true);
    setError(null);
    const askedQuestion = question.trim();

    try {
      const result = await askRepo(repoId, askedQuestion, 8, conversationId);
      if (result.conversation_id) {
        setConversationId(result.conversation_id);
      }
      setHistory((prev) => [
        {
          question: askedQuestion,
          answer: result.answer,
          citations: result.citations,
          unverified: result.unverified_citation_markers,
          chunksRetrieved: result.chunks_retrieved,
        },
        ...prev,
      ]);
      setQuestion("");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to get an answer.");
    } finally {
      setLoading(false);
    }
  }

  async function handleCitationClick(citation) {
    setSelectedCitation(citation);
    setLoadingFile(true);
    try {
      const files = await listRepoFiles(repoId);
      const matched = (files || []).find((f) => f.path === citation.file_path);
      if (matched) {
        const detail = await getFileDetail(repoId, matched.id);
        setFileDetail(detail);
      } else {
        setFileDetail(null);
      }
    } catch (err) {
      console.error("Failed to fetch file content for citation:", err);
      setFileDetail(null);
    } finally {
      setLoadingFile(false);
    }
  }

  return (
    <div className="space-y-6">
      <form onSubmit={handleAsk} className="flex gap-2">
        <Textarea
          placeholder="How does authentication work in this codebase?"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleAsk(e);
            }
          }}
          className="min-h-[60px]"
        />
        <Button type="submit" disabled={loading || !question.trim()} className="self-end">
          <Send className="h-4 w-4" />
        </Button>
      </form>

      {error && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Couldn't get an answer</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {loading && (
        <div className="space-y-2">
          <Skeleton className="h-4 w-3/4" />
          <Skeleton className="h-4 w-1/2" />
        </div>
      )}

      <div className="space-y-8">
        {history.map((entry, i) => (
          <div key={i} className="space-y-3">
            <p className="font-medium text-sm text-muted-foreground">{entry.question}</p>
            <AnswerText
              text={entry.answer}
              citations={entry.citations}
              onSelectCitation={handleCitationClick}
            />

            {entry.citations.length > 0 && (
              <div className="grid gap-2 sm:grid-cols-2 pt-1">
                {entry.citations.map((c) => (
                  <CitationCard
                    key={c.marker}
                    citation={c}
                    onSelect={handleCitationClick}
                  />
                ))}
              </div>
            )}

            {entry.unverified.length > 0 && (
              <p className="text-xs text-amber-600">
                Note: the model referenced {entry.unverified.length} citation
                marker(s) that couldn't be verified against retrieved
                context — these were omitted above.
              </p>
            )}

            <p className="text-xs text-muted-foreground">
              {entry.chunksRetrieved} code chunks retrieved via hybrid search
            </p>
          </div>
        ))}
      </div>

      {/* Code viewer modal on citation click */}
      <Dialog open={!!selectedCitation} onOpenChange={(open) => !open && setSelectedCitation(null)}>
        <DialogContent className="max-w-3xl max-h-[85vh] flex flex-col p-6">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <FileCode className="h-5 w-5 text-primary" />
              <span>{selectedCitation?.name}</span>
            </DialogTitle>
            <DialogDescription className="atlas-code text-xs">
              {selectedCitation?.file_path}:{selectedCitation?.start_line}-{selectedCitation?.end_line}
            </DialogDescription>
          </DialogHeader>

          <div className="flex-1 overflow-y-auto mt-2">
            {loadingFile ? (
              <div className="space-y-2 py-4">
                <Skeleton className="h-6 w-full" />
                <Skeleton className="h-6 w-full" />
                <Skeleton className="h-6 w-3/4" />
              </div>
            ) : fileDetail ? (
              <CodeViewer
                filePath={fileDetail.path}
                sourceCode={fileDetail.content}
                language={fileDetail.language}
                startLine={1}
                highlightRange={
                  selectedCitation
                    ? [selectedCitation.start_line, selectedCitation.end_line]
                    : null
                }
              />
            ) : (
              <p className="text-sm text-muted-foreground py-4">
                Unable to load full file content.
              </p>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
