import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { cx } from "@/design/cx";
import { ErrorState, Skeleton } from "@/design/states";
import { duration, number } from "@/lib/format";
import { useSummary } from "@/lib/queries";
import type { Figure as Value } from "@/lib/types";

function change({ value, previous }: Value, percent: boolean, unit = ""): string {
  if (value === null || previous === null) return "";
  const diff = value - previous;
  if (Math.round(diff) === 0) return "no change";
  const sign = diff > 0 ? "+" : "−";
  if (percent && previous > 0) return `${sign}${number(Math.round((Math.abs(diff) / previous) * 100))}%`;
  return `${sign}${unit ? duration(Math.abs(diff)) : number(Math.abs(Math.round(diff)))}`;
}

function Cell({
  to,
  caption,
  value,
  note,
  extra,
}: {
  to: string;
  caption: string;
  value: ReactNode;
  note: string;
  extra?: ReactNode;
}) {
  return (
    <div className="min-w-0 flex-1 border-line px-4 py-3 not-first:border-l max-md:basis-1/2 max-md:odd:border-l-0">
      <dt className="text-label text-ink-2">{caption}</dt>
      <dd className="mt-0.5">
        <Link to={to} className="num text-figure leading-9 whitespace-nowrap max-lg:text-title tracking-[-0.03em] hover:underline hover:decoration-1 hover:underline-offset-4">
          {value}
        </Link>
        <span className="block text-label text-ink-2">{note || " "}</span>
        {extra}
      </dd>
    </div>
  );
}

export function FigureStrip() {
  const { data, error, refetch } = useSummary();
  if (error && !data) return <ErrorState error={error} retry={() => void refetch()} />;
  if (!data) {
    return (
      <div className="flex rounded border bg-surface" role="status" aria-label="Loading">
        {[0, 1, 2, 3, 4].map((i) => (
          <div key={i} className={cx("flex-1 space-y-3 px-4 py-4", i > 0 && "border-l")}>
            <Skeleton className="h-2.5 w-20" />
            <Skeleton className="h-6 w-24" />
            <Skeleton className="h-2.5 w-28" />
          </div>
        ))}
      </div>
    );
  }
  const vs = (text: string, period: string) => (text ? `${text} vs ${period}` : "");
  const mttr = data.mttr_minutes.value;
  return (
    <dl className="flex flex-wrap rounded border bg-surface">
      <Cell
        to="/events?from=24h"
        caption="Events, last 24 h"
        value={number(data.events_24h.value ?? 0)}
        note={vs(change(data.events_24h, true), "the day before")}
      />
      <Cell to="/events" caption="Events, all time" value={number(data.events_total)} note="kept in the log" />
      <Cell
        to="/alerts"
        caption="Open alerts"
        value={number(data.open_alerts.value ?? 0)}
        note={vs(change(data.open_alerts, false), "24 h ago")}
      />
      <Cell
        to="/alerts?severity=critical&severity=high"
        caption="Critical and high, open"
        value={number(data.urgent_open.value ?? 0)}
        note={vs(change(data.urgent_open, false), "24 h ago")}
      />
      <Cell
        to="/alerts?status=resolved"
        caption="Mean time to resolve, 7 d"
        value={mttr === null ? "–" : duration(mttr)}
        note={mttr === null ? "nothing resolved yet" : vs(change(data.mttr_minutes, false, "min"), "the week before")}
      />
    </dl>
  );
}
