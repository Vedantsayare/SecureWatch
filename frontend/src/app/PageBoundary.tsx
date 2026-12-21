import { Component, type ReactNode } from "react";

import { Button } from "@/design/controls";
import { EmptyState } from "@/design/states";

/** Keeps a fault in one page from taking the navigation and the live connection with it. */
export class PageBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert">
        <EmptyState
          title="This page stopped working."
          action={
            <Button
              onClick={() => {
                window.location.reload();
              }}
            >
              Reload the page
            </Button>
          }
        >
          The rest of SecureWatch is not affected. Your alerts are still being recorded.
        </EmptyState>
      </div>
    );
  }
}
