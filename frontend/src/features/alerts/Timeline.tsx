import { Link } from "react-router-dom";

import { SeverityMark } from "@/design/badges";
import { cx } from "@/design/cx";
import { Time } from "@/design/data";
import type { TimelineEntry } from "@/lib/types";

/** A logbook: time in the margin, one line per entry, notes set apart. */
export function Timeline({ entries }: { entries: TimelineEntry[] }) {
  return (
    <ol className="border-l border-line-strong">
      {entries.map((entry, i) => (
        <li key={i} className="relative pb-3.5 pl-4 last:pb-0">
          <span
            aria-hidden="true"
            className={cx(
              "absolute top-[7px] -left-[3.5px] size-[6px] rounded-full",
              entry.outcome === "failure" ? "bg-fill-critical" : entry.kind === "raised" ? "bg-ink" : "bg-ink-3",
            )}
          />
          <div className="flex items-baseline gap-2 text-table">
            {entry.severity && entry.kind === "alert" && <SeverityMark severity={entry.severity} className="self-center" />}
            <p className="min-w-0 flex-1 break-words">
              {entry.actor && <span className="font-medium">{entry.actor} </span>}
              {entry.alert_id ? (
                <Link to={`/alerts/${entry.alert_id}`} className="hover:underline">
                  {entry.text}
                </Link>
              ) : (
                entry.text
              )}
            </p>
            <Time at={entry.at} className="shrink-0 text-label text-ink-2" />
          </div>
          {entry.body && (
            <p className="mt-1 border-l-2 border-line pl-2.5 text-table break-words whitespace-pre-wrap text-ink-2">
              {entry.body}
            </p>
          )}
        </li>
      ))}
    </ol>
  );
}
