import { useState, useEffect } from "react";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { getSymbolCallers, getSymbolCallees } from "@/lib/api";
import { ArrowRight, ArrowLeft, GitFork, AlertCircle } from "lucide-react";

/**
 * DependencyGraph renders caller and callee relationships for a selected symbol.
 */
export function DependencyGraph({ repoId, symbol }) {
  const [callers, setCallers] = useState([]);
  const [callees, setCallees] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!symbol?.id) return;

    async function loadGraph() {
      setLoading(true);
      setError(null);
      try {
        const [callersData, calleesData] = await Promise.all([
          getSymbolCallers(repoId, symbol.id),
          getSymbolCallees(repoId, symbol.id),
        ]);
        setCallers(callersData || []);
        setCallees(calleesData || []);
      } catch {
        setError("Failed to load call graph dependencies.");
      } finally {
        setLoading(false);
      }
    }

    loadGraph();
  }, [repoId, symbol]);

  if (!symbol) {
    return (
      <div className="text-center py-10 text-muted-foreground text-sm">
        Select a symbol to explore its call hierarchy.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 border-b pb-3">
        <GitFork className="h-4 w-4 text-primary" />
        <h3 className="font-semibold text-sm">
          Call Graph for <span className="atlas-code text-primary font-mono">{symbol.name}</span>
        </h3>
        <Badge variant="secondary" className="text-xs uppercase">
          {symbol.symbol_type}
        </Badge>
      </div>

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
        </div>
      ) : error ? (
        <p className="text-destructive text-sm flex items-center gap-1.5">
          <AlertCircle className="h-4 w-4" /> {error}
        </p>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-start">
          {/* Callers */}
          <Card className="bg-muted/15">
            <CardHeader className="p-3 border-b bg-muted/30">
              <CardTitle className="text-xs font-semibold flex items-center gap-1.5 text-muted-foreground">
                <ArrowRight className="h-3.5 w-3.5 text-blue-500" />
                Callers ({callers.length})
              </CardTitle>
            </CardHeader>
            <CardContent className="p-2 space-y-1.5 max-h-64 overflow-y-auto">
              {callers.length === 0 ? (
                <p className="text-xs text-muted-foreground p-2 italic">No callers detected</p>
              ) : (
                callers.map((c) => (
                  <div
                    key={c.id}
                    className="p-2 rounded bg-card border text-xs flex items-center justify-between truncate"
                  >
                    <span className="font-mono truncate">{c.name}</span>
                    <Badge variant="outline" className="text-[10px] ml-1 shrink-0">
                      {c.symbol_type}
                    </Badge>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          {/* Current Target Node */}
          <Card className="border-primary bg-primary/5 shadow-sm">
            <CardHeader className="p-3 border-b bg-primary/10">
              <CardTitle className="text-xs font-bold text-center text-primary">Target Symbol</CardTitle>
            </CardHeader>
            <CardContent className="p-4 text-center space-y-2">
              <p className="font-mono font-bold text-sm break-all">{symbol.name}</p>
              {symbol.signature && (
                <p className="text-xs text-muted-foreground font-mono truncate">{symbol.signature}</p>
              )}
              {symbol.parent_class && (
                <Badge variant="outline" className="text-[10px]">
                  Class: {symbol.parent_class}
                </Badge>
              )}
            </CardContent>
          </Card>

          {/* Callees */}
          <Card className="bg-muted/15">
            <CardHeader className="p-3 border-b bg-muted/30">
              <CardTitle className="text-xs font-semibold flex items-center gap-1.5 text-muted-foreground">
                <ArrowLeft className="h-3.5 w-3.5 text-emerald-500" />
                Callees ({callees.length})
              </CardTitle>
            </CardHeader>
            <CardContent className="p-2 space-y-1.5 max-h-64 overflow-y-auto">
              {callees.length === 0 ? (
                <p className="text-xs text-muted-foreground p-2 italic">No calls made</p>
              ) : (
                callees.map((c) => (
                  <div
                    key={c.id}
                    className="p-2 rounded bg-card border text-xs flex items-center justify-between truncate"
                  >
                    <span className="font-mono truncate">{c.name}</span>
                    <Badge variant="outline" className="text-[10px] ml-1 shrink-0">
                      {c.symbol_type}
                    </Badge>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
