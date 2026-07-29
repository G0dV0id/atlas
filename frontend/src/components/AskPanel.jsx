import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { Send, FileCode, AlertTriangle } from "lucide-react";
import { askRepo, ApiError } from "@/lib/api";

/**
 * Renders answer text with inline [N] citation markers replaced by
 * small superscript-style badges. This is a deliberately simple regex
 * split rather than a markdown renderer — see generation.py on the
 * backend for exactly how these markers are produced and verified
 * before ever reaching this component. Every marker rendered here has
 * ALREADY been verified backend-side to correspond to a real citation
 * (unverified ones are filtered out server-side, per Theory 1.7) — this
 * component's job is purely presentation, not verification.
 */
function AnswerText({ text, citations }) {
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
                <Badge variant="secondary" className="cursor-default">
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

function CitationCard({ citation }) {
  return (
    <Card className="bg-muted/40">
      <CardContent className="p-3 flex items-start gap-3">
        <Badge className="mt-0.5 shrink-0">{citation.marker}</Badge>
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-sm font-medium">
            <FileCode className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
            <span className="truncate">{citation.name}</span>
          </div>
          <p className="text-xs text-muted-foreground atlas-code mt-0.5">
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
            <AnswerText text={entry.answer} citations={entry.citations} />

            {entry.citations.length > 0 && (
              <div className="grid gap-2 sm:grid-cols-2 pt-1">
                {entry.citations.map((c) => (
                  <CitationCard key={c.marker} citation={c} />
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
    </div>
  );
}
