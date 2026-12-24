import { useState, useEffect, useRef } from "react";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { useDebounce } from "@/hooks/useDebounce";
import { listRepoSymbols } from "@/lib/api";
import { Search, Code2, Loader2 } from "lucide-react";

/**
 * SearchBar allows instant filtered symbol discovery across the repo.
 */
export function SearchBar({ repoId, onSelectSymbol }) {
  const [searchTerm, setSearchTerm] = useState("");
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [isOpen, setIsOpen] = useState(false);
  const [selectedIndex, setSelectedIndex] = useState(-1);
  const wrapperRef = useRef(null);

  const debouncedSearch = useDebounce(searchTerm, 250);

  useEffect(() => {
    async function search() {
      if (!debouncedSearch.trim()) {
        setResults([]);
        setIsOpen(false);
        return;
      }

      setLoading(true);
      try {
        const data = await listRepoSymbols(repoId);
        const filtered = (data.items || [])
          .filter((sym) =>
            sym.name.toLowerCase().includes(debouncedSearch.toLowerCase()) ||
            (sym.parent_class && sym.parent_class.toLowerCase().includes(debouncedSearch.toLowerCase()))
          )
          .slice(0, 8);
        setResults(filtered);
        setIsOpen(true);
      } catch (err) {
        console.error("Symbol search failed:", err);
      } finally {
        setLoading(false);
      }
    }

    search();
  }, [debouncedSearch, repoId]);

  // Click outside to close
  useEffect(() => {
    function handleClickOutside(e) {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target)) {
        setIsOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  function handleKeyDown(e) {
    if (!isOpen || results.length === 0) return;

    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIndex((prev) => (prev < results.length - 1 ? prev + 1 : 0));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIndex((prev) => (prev > 0 ? prev - 1 : results.length - 1));
    } else if (e.key === "Enter" && selectedIndex >= 0) {
      e.preventDefault();
      handleSelect(results[selectedIndex]);
    } else if (e.key === "Escape") {
      setIsOpen(false);
    }
  }

  function handleSelect(symbol) {
    setIsOpen(false);
    setSearchTerm("");
    if (onSelectSymbol) {
      onSelectSymbol(symbol);
    }
  }

  return (
    <div ref={wrapperRef} className="relative w-full max-w-md">
      <div className="relative">
        <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
        <Input
          placeholder="Quick search symbols (e.g. login, verify)..."
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
          onFocus={() => results.length > 0 && setIsOpen(true)}
          onKeyDown={handleKeyDown}
          className="pl-9 pr-8"
        />
        {loading && <Loader2 className="absolute right-2.5 top-2.5 h-4 w-4 animate-spin text-muted-foreground" />}
      </div>

      {isOpen && results.length > 0 && (
        <div className="absolute z-50 mt-1 w-full rounded-md border bg-popover text-popover-foreground shadow-lg overflow-hidden">
          <ul className="max-h-60 overflow-y-auto p-1 divide-y divide-border/50">
            {results.map((sym, idx) => (
              <li
                key={sym.id}
                onClick={() => handleSelect(sym)}
                onMouseEnter={() => setSelectedIndex(idx)}
                className={`flex items-center justify-between p-2 rounded cursor-pointer text-xs transition-colors ${
                  idx === selectedIndex ? "bg-accent text-accent-foreground" : "hover:bg-muted"
                }`}
              >
                <div className="flex items-center gap-2 truncate">
                  <Code2 className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                  <span className="font-medium truncate">{sym.name}</span>
                  {sym.parent_class && (
                    <span className="text-muted-foreground truncate">({sym.parent_class})</span>
                  )}
                </div>
                <Badge variant="outline" className="text-[10px] uppercase ml-2 shrink-0">
                  {sym.symbol_type}
                </Badge>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
