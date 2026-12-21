import type { ReactNode } from "react";

import { messageOf } from "@/lib/api";

import { Button } from "./controls";
import { cx } from "./cx";

export function Skeleton({ className }: { className?: string }) {
  return <span aria-hidden="true" className={cx("block rounded-[2px] bg-line/70", className ?? "h-3 w-24")} />;
}

/** Lines the size of table rows, so nothing jumps when the data arrives. */
export function SkeletonRows({ rows = 8, height = "h-9" }: { rows?: number; height?: string }) {
  return (
    <div role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className={cx("flex items-center gap-6 border-b px-4 last:border-b-0", height)}>
          <Skeleton className="h-2.5 w-14" />
          <Skeleton className={cx("h-2.5 flex-1", ["max-w-72", "max-w-96", "max-w-80"][i % 3])} />
          <Skeleton className="h-2.5 w-24" />
          <Skeleton className="h-2.5 w-16" />
        </div>
      ))}
    </div>
  );
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="px-4 py-8">
      <p className="text-base">{title}</p>
      {children && <div className="mt-1 max-w-xl text-table text-ink-2">{children}</div>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, retry }: { error: unknown; retry: () => void }) {
  return (
    <div role="alert" className="px-4 py-8">
      <p>This did not load.</p>
      <p className="mt-1 text-table text-ink-2">{messageOf(error)}</p>
      <Button size="sm" className="mt-3" onClick={retry}>
        Try again
      </Button>
    </div>
  );
}

export function Panel({
  title,
  aside,
  children,
  className,
  flush,
}: {
  title: string;
  aside?: ReactNode;
  children: ReactNode;
  className?: string;
  flush?: boolean;
}) {
  return (
    <section className={cx("flex min-w-0 flex-col rounded border bg-surface", className)} aria-label={title}>
      <header className="flex h-10 shrink-0 items-center justify-between gap-4 border-b px-4">
        <h2 className="text-table font-medium">{title}</h2>
        {aside && <div className="text-label text-ink-2">{aside}</div>}
      </header>
      <div className={cx("min-h-0 flex-1", !flush && "p-4")}>{children}</div>
    </section>
  );
}
