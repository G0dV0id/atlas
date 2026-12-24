import { useState, useEffect, useCallback } from "react";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { getRepoCosts } from "@/lib/api";
import { DollarSign, Cpu, RefreshCw, AlertCircle } from "lucide-react";

/**
 * CostPanel displays API token metrics and estimated USD billing for the repository.
 */
export function CostPanel({ repoId }) {
  const [costData, setCostData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadCosts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getRepoCosts(repoId);
      setCostData(data);
    } catch {
      setError("Failed to load API cost analytics.");
    } finally {
      setLoading(false);
    }
  }, [repoId]);

  useEffect(() => {
    loadCosts();
  }, [loadCosts]);

  if (loading) {
    return (
      <div className="space-y-4 py-4">
        <Skeleton className="h-28" />
        <Skeleton className="h-48" />
      </div>
    );
  }

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertCircle className="h-4 w-4" />
        <AlertDescription>{error}</AlertDescription>
      </Alert>
    );
  }

  const totalTokens = (costData?.operations || []).reduce(
    (acc, op) => acc + op.input_tokens + op.output_tokens,
    0
  );

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold flex items-center gap-2">
            <DollarSign className="h-5 w-5 text-emerald-600" />
            API Usage & Cost Analytics
          </h2>
          <p className="text-xs text-muted-foreground mt-0.5">
            Real-time token metrics and estimated operational expenses.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={loadCosts} className="flex items-center gap-1.5 text-xs">
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </Button>
      </div>

      {/* Summary Highlights */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card className="bg-emerald-500/5 border-emerald-500/20 shadow-sm">
          <CardContent className="p-4">
            <p className="text-xs font-semibold text-muted-foreground uppercase">Estimated Total Cost</p>
            <p className="text-2xl font-bold text-emerald-600 dark:text-emerald-400 mt-1">
              ${costData?.total_cost_usd?.toFixed(4) || "0.0000"}
            </p>
            <p className="text-[11px] text-muted-foreground mt-1">Calculated at standard provider rates</p>
          </CardContent>
        </Card>

        <Card className="shadow-sm">
          <CardContent className="p-4">
            <p className="text-xs font-semibold text-muted-foreground uppercase">Total Tokens Processed</p>
            <p className="text-2xl font-bold text-foreground mt-1">
              {totalTokens.toLocaleString()}
            </p>
            <p className="text-[11px] text-muted-foreground mt-1">Input + output across all operations</p>
          </CardContent>
        </Card>

        <Card className="shadow-sm">
          <CardContent className="p-4">
            <p className="text-xs font-semibold text-muted-foreground uppercase">Operations Tracked</p>
            <p className="text-2xl font-bold text-foreground mt-1">
              {costData?.operations?.length || 0}
            </p>
            <p className="text-[11px] text-muted-foreground mt-1">Embeddings, generation, reviews, etc.</p>
          </CardContent>
        </Card>
      </div>

      {/* Breakdown by Operation */}
      <Card>
        <CardHeader className="p-4 border-b bg-muted/20">
          <CardTitle className="text-sm font-semibold flex items-center gap-2">
            <Cpu className="h-4 w-4 text-primary" />
            Cost & Token Breakdown
          </CardTitle>
        </CardHeader>
        <CardContent className="p-0 overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-muted/40 text-muted-foreground uppercase text-[10px] border-b">
              <tr>
                <th className="p-3">Operation</th>
                <th className="p-3 text-right">Calls</th>
                <th className="p-3 text-right">Input Tokens</th>
                <th className="p-3 text-right">Output Tokens</th>
                <th className="p-3 text-right">Cost (USD)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {costData?.operations?.length === 0 ? (
                <tr>
                  <td colSpan={5} className="p-4 text-center text-muted-foreground italic">
                    No external API operations recorded yet.
                  </td>
                </tr>
              ) : (
                costData?.operations?.map((op) => (
                  <tr key={op.operation} className="hover:bg-muted/30">
                    <td className="p-3 font-medium flex items-center gap-2">
                      <Badge variant="outline" className="capitalize text-[10px]">
                        {op.operation}
                      </Badge>
                    </td>
                    <td className="p-3 text-right font-mono">{op.call_count}</td>
                    <td className="p-3 text-right font-mono">{op.input_tokens.toLocaleString()}</td>
                    <td className="p-3 text-right font-mono">{op.output_tokens.toLocaleString()}</td>
                    <td className="p-3 text-right font-mono font-semibold text-emerald-600 dark:text-emerald-400">
                      ${op.total_cost_usd.toFixed(5)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {costData?.disclaimer && (
        <p className="text-[11px] text-muted-foreground italic">
          * {costData.disclaimer}
        </p>
      )}
    </div>
  );
}
