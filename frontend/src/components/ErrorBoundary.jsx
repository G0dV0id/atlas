import React from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { AlertTriangle, RefreshCw } from "lucide-react";

/**
 * ErrorBoundary catches rendering errors in child components (such as specific tabs)
 * to prevent the entire application from crashing.
 */
export class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidCatch(error, errorInfo) {
    console.error("ErrorBoundary caught an error:", error, errorInfo);
  }

  handleReset = () => {
    this.setState({ hasError: false, error: null });
  };

  render() {
    if (this.state.hasError) {
      return (
        <div className="py-6">
          <Alert variant="destructive" className="space-y-3">
            <AlertTriangle className="h-4 w-4" />
            <AlertTitle>Component Error</AlertTitle>
            <AlertDescription className="text-sm">
              {this.state.error?.message || "An unexpected error occurred while rendering this section."}
            </AlertDescription>
            <div>
              <Button variant="outline" size="sm" onClick={this.handleReset} className="mt-2 flex items-center gap-1.5">
                <RefreshCw className="h-3.5 w-3.5" />
                Retry
              </Button>
            </div>
          </Alert>
        </div>
      );
    }

    return this.props.children;
  }
}
