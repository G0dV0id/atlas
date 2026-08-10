import { useState, useEffect, useMemo } from "react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Search } from "lucide-react";
import { listRepoSymbols } from "@/lib/api";

const TYPE_FILTERS = [
  { value: null, label: "All" },
  { value: "function", label: "Functions" },
  { value: "class", label: "Classes" },
  { value: "method", label: "Methods" },
];

/**
 * Browses every symbol extracted by the Week 1 parser (see
 * backend/app/parser.py). This is the most direct way to manually
 * verify parsing quality against a real repo — exactly the "definition
 * of done" check described for Week 1: read real entries, not just
 * trust a count.
 */
export function SymbolsPanel({ repoId }) {
  const [symbols, setSymbols] = useState([]);
  const [typeFilter, setTypeFilter] = useState(null);
  const [searchText, setSearchText] = useState("");
  const [selected, setSelected] = useState(null);

  useEffect(() => {
    listRepoSymbols(repoId, typeFilter).then(data => setSymbols(data.items || data)).catch(() => {});
  }, [repoId, typeFilter]);

  const filtered = useMemo(() => {
    if (!searchText) return symbols;
    const lower = searchText.toLowerCase();
    return symbols.filter(
      (s) =>
        s.name.toLowerCase().includes(lower) ||
        (s.parent_class && s.parent_class.toLowerCase().includes(lower))
    );
  }, [symbols, searchText]);

  return (
    <div className="grid gap-4 md:grid-cols-[320px_1fr]">
      <div className="space-y-2">
        <div className="flex gap-1.5 flex-wrap">
          {TYPE_FILTERS.map((f) => (
            <button
              key={f.label}
              onClick={() => setTypeFilter(f.value)}
              className={`px-2.5 py-1 rounded-md text-xs font-medium border transition-colors ${
                typeFilter === f.value
                  ? "bg-primary text-primary-foreground border-primary"
                  : "bg-background hover:bg-accent"
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <div className="relative">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <input
            className="w-full h-9 rounded-md border border-input bg-transparent pl-8 pr-3 text-sm shadow-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            placeholder="Search by name…"
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
          />
        </div>

        <div className="border rounded-md max-h-[480px] overflow-y-auto">
          {filtered.map((s) => (
            <button
              key={s.id}
              onClick={() => setSelected(s)}
              className={`w-full text-left px-3 py-2 text-sm hover:bg-accent transition-colors border-b last:border-b-0 ${
                selected?.id === s.id ? "bg-accent" : ""
              }`}
            >
              <div className="flex items-center gap-1.5">
                <Badge variant="outline" className="text-[10px] px-1 py-0">
                  {s.symbol_type}
                </Badge>
                <span className="atlas-code truncate">
                  {s.parent_class ? `${s.parent_class}.` : ""}
                  {s.name}
                </span>
              </div>
            </button>
          ))}
          {filtered.length === 0 && (
            <p className="text-sm text-muted-foreground p-3">No symbols match.</p>
          )}
        </div>
      </div>

      <div>
        {!selected && (
          <div className="flex items-center justify-center h-full py-16 text-center text-muted-foreground text-sm">
            Select a symbol to view its signature and docstring.
          </div>
        )}
        {selected && (
          <Card>
            <CardContent className="p-4 space-y-3">
              <div>
                <div className="flex items-center gap-2">
                  <Badge>{selected.symbol_type}</Badge>
                  <span className="font-medium atlas-code">
                    {selected.parent_class ? `${selected.parent_class}.` : ""}
                    {selected.name}
                  </span>
                </div>
                <p className="text-xs text-muted-foreground mt-1">
                  Lines {selected.start_line}-{selected.end_line}
                </p>
              </div>

              {selected.signature && (
                <pre className="atlas-code text-sm bg-muted rounded-md p-3 overflow-x-auto">
                  {selected.signature}
                </pre>
              )}

              {selected.docstring && (
                <p className="text-sm text-muted-foreground italic">"{selected.docstring}"</p>
              )}

              {selected.calls?.length > 0 && (
                <div>
                  <p className="text-xs font-medium text-muted-foreground mb-1">Calls</p>
                  <div className="flex flex-wrap gap-1">
                    {selected.calls.map((call, i) => (
                      <Badge key={i} variant="secondary" className="atlas-code">
                        {call}
                      </Badge>
                    ))}
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
