import { Badge } from "@/components/ui/badge";
import { Loader2 } from "lucide-react";

// Maps the backend's Repo.status state machine (see backend/app/models.py)
// to a badge variant + human label. Keeping this mapping in one place
// means the whole dashboard describes repo status consistently.
const STATUS_CONFIG = {
  pending: { label: "Pending", variant: "secondary", spinning: true },
  cloning: { label: "Cloning", variant: "secondary", spinning: true },
  parsing: { label: "Parsing", variant: "secondary", spinning: true },
  ready: { label: "Ready to embed", variant: "warning", spinning: false },
  embedding: { label: "Embedding", variant: "secondary", spinning: true },
  indexed: { label: "Indexed", variant: "success", spinning: false },
  failed: { label: "Failed", variant: "destructive", spinning: false },
};

export function StatusBadge({ status }) {
  const config = STATUS_CONFIG[status] || { label: status, variant: "outline", spinning: false };

  return (
    <Badge variant={config.variant} className="gap-1">
      {config.spinning && <Loader2 className="h-3 w-3 animate-spin" />}
      {config.label}
    </Badge>
  );
}
