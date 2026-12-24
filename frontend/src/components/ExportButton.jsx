import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Download, Check } from "lucide-react";

/**
 * ExportButton downloads any structured JSON report to the user's browser.
 */
export function ExportButton({ data, filename = "atlas-export.json", label = "Export Report", size = "sm" }) {
  const [downloaded, setDownloaded] = useState(false);

  function handleExport() {
    try {
      const jsonStr = JSON.stringify(data, null, 2);
      const blob = new Blob([jsonStr], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);

      setDownloaded(true);
      setTimeout(() => setDownloaded(false), 2000);
    } catch (err) {
      console.error("Export failed:", err);
    }
  }

  return (
    <Button
      variant="outline"
      size={size}
      onClick={handleExport}
      disabled={!data}
      className="flex items-center gap-1.5 text-xs"
    >
      {downloaded ? (
        <>
          <Check className="h-3.5 w-3.5 text-green-600" />
          Exported
        </>
      ) : (
        <>
          <Download className="h-3.5 w-3.5" />
          {label}
        </>
      )}
    </Button>
  );
}
