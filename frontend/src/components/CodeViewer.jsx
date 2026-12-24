import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Check, Copy, FileCode } from "lucide-react";

/**
 * CodeViewer component renders source code with line numbering and highlights
 * specific line ranges (e.g. from citation markers).
 */
export function CodeViewer({
  filePath,
  sourceCode,
  language = "python",
  startLine = 1,
  endLine = null,
  highlightRange = null, // [start, end]
}) {
  const [copied, setCopied] = useState(false);

  const lines = (sourceCode || "").split("\n");
  const actualEndLine = endLine || startLine + lines.length - 1;

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(sourceCode);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // ignore
    }
  }

  return (
    <div className="rounded-md border bg-muted/20 overflow-hidden font-mono text-xs">
      {filePath && (
        <div className="flex items-center justify-between px-3 py-2 border-b bg-muted/40 text-muted-foreground">
          <div className="flex items-center gap-2 truncate">
            <FileCode className="h-4 w-4 shrink-0 text-foreground" />
            <span className="font-semibold text-foreground truncate">{filePath}</span>
            <Badge variant="outline" className="text-[10px] px-1.5 py-0">
              {language}
            </Badge>
            <span className="text-[11px]">
              lines {startLine}-{actualEndLine}
            </span>
          </div>
          <Button variant="ghost" size="icon" className="h-7 w-7" onClick={handleCopy}>
            {copied ? <Check className="h-3.5 w-3.5 text-green-600" /> : <Copy className="h-3.5 w-3.5" />}
          </Button>
        </div>
      )}

      <div className="overflow-x-auto max-h-[500px] p-3 text-foreground atlas-code leading-relaxed">
        <table className="w-full border-collapse">
          <tbody>
            {lines.map((line, idx) => {
              const currentLineNum = startLine + idx;
              const isHighlighted =
                highlightRange &&
                currentLineNum >= highlightRange[0] &&
                currentLineNum <= highlightRange[1];

              return (
                <tr
                  key={idx}
                  className={`transition-colors ${
                    isHighlighted ? "bg-amber-500/15 font-semibold text-amber-900 dark:text-amber-200" : "hover:bg-muted/50"
                  }`}
                >
                  <td className="w-10 pr-3 select-none text-right text-muted-foreground/60 align-top">
                    {currentLineNum}
                  </td>
                  <td className="whitespace-pre pl-2 align-top break-all">{line || "\n"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
