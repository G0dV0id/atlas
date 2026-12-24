import { useState, useEffect } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { listRepoFiles, listRepoSymbols } from "@/lib/api";
import { FileCode, Code2, Layers, FolderGit2 } from "lucide-react";

/**
 * RepoStats displays high-level metadata and breakdown statistics for a repository.
 */
export function RepoStats({ repoId }) {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadStats() {
      setLoading(true);
      try {
        const [files, symbolsData] = await Promise.all([
          listRepoFiles(repoId),
          listRepoSymbols(repoId, null),
        ]);

        const langCounts = {};
        (files || []).forEach((f) => {
          langCounts[f.language] = (langCounts[f.language] || 0) + 1;
        });

        const symbolTypeCounts = {};
        (symbolsData.items || []).forEach((s) => {
          symbolTypeCounts[s.symbol_type] = (symbolTypeCounts[s.symbol_type] || 0) + 1;
        });

        setStats({
          totalFiles: (files || []).length,
          totalSymbols: symbolsData.total || (symbolsData.items || []).length,
          languages: langCounts,
          symbolTypes: symbolTypeCounts,
        });
      } catch (err) {
        console.error("Failed to load repo stats:", err);
      } finally {
        setLoading(false);
      }
    }

    loadStats();
  }, [repoId]);

  if (loading) {
    return (
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
        <Skeleton className="h-20" />
        <Skeleton className="h-20" />
        <Skeleton className="h-20" />
        <Skeleton className="h-20" />
      </div>
    );
  }

  if (!stats) return null;

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
      <Card className="bg-card shadow-sm">
        <CardContent className="p-3 flex items-center gap-3">
          <div className="p-2 rounded-lg bg-blue-500/10 text-blue-600 dark:text-blue-400">
            <FileCode className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs text-muted-foreground font-medium">Source Files</p>
            <p className="text-lg font-bold">{stats.totalFiles}</p>
          </div>
        </CardContent>
      </Card>

      <Card className="bg-card shadow-sm">
        <CardContent className="p-3 flex items-center gap-3">
          <div className="p-2 rounded-lg bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
            <Code2 className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs text-muted-foreground font-medium">AST Symbols</p>
            <p className="text-lg font-bold">{stats.totalSymbols}</p>
          </div>
        </CardContent>
      </Card>

      <Card className="bg-card shadow-sm">
        <CardContent className="p-3 flex items-center gap-3">
          <div className="p-2 rounded-lg bg-amber-500/10 text-amber-600 dark:text-amber-400">
            <Layers className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <p className="text-xs text-muted-foreground font-medium">Languages</p>
            <div className="flex flex-wrap gap-1 mt-0.5">
              {Object.entries(stats.languages).map(([lang, count]) => (
                <Badge key={lang} variant="secondary" className="text-[10px] px-1 py-0 capitalize">
                  {lang}: {count}
                </Badge>
              ))}
            </div>
          </div>
        </CardContent>
      </Card>

      <Card className="bg-card shadow-sm">
        <CardContent className="p-3 flex items-center gap-3">
          <div className="p-2 rounded-lg bg-purple-500/10 text-purple-600 dark:text-purple-400">
            <FolderGit2 className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <p className="text-xs text-muted-foreground font-medium">Symbol Types</p>
            <div className="flex flex-wrap gap-1 mt-0.5">
              {Object.entries(stats.symbolTypes).map(([type, count]) => (
                <Badge key={type} variant="outline" className="text-[10px] px-1 py-0 capitalize">
                  {type}: {count}
                </Badge>
              ))}
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
