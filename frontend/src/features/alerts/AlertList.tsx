import { Link } from "react-router-dom";

import { SeverityBadge, StatusBadge } from "@/design/badges";
import { Time } from "@/design/data";
import type { RelatedAlert } from "@/lib/types";

/** Alerts named on the page of an incident or an address. */
export function AlertList({ alerts }: { alerts: RelatedAlert[] }) {
  return (
    <ul className="divide-y divide-line">
      {alerts.map((a) => (
        <li key={a.id} className="flex h-9 items-center gap-3 px-4 text-table">
          <span className="w-20 shrink-0">
            <SeverityBadge severity={a.severity} />
          </span>
          <Link to={`/alerts/${a.id}`} className="min-w-0 flex-1 truncate hover:underline" title={a.title}>
            {a.title}
          </Link>
          <StatusBadge status={a.status} />
          <Time at={a.last_seen} className="w-24 text-right text-label text-ink-2" />
        </li>
      ))}
    </ul>
  );
}
