import { Link } from "react-router-dom";

import { useMe } from "@/app/auth";
import { RiskBar, SeverityBadge } from "@/design/badges";
import { Button } from "@/design/controls";
import { Ip, Time } from "@/design/data";
import { ErrorState, Skeleton } from "@/design/states";
import { useToast } from "@/design/toast";
import { messageOf } from "@/lib/api";
import { plural } from "@/lib/format";
import { useAssign, useAttention, useSummary } from "@/lib/queries";
import type { Alert, IpRow } from "@/lib/types";

/** The first question of a shift: what is nobody looking at yet? */
export function Attention() {
  const { data, error, refetch } = useAttention();
  const summary = useSummary().data;
  if (error && !data) return <ErrorState error={error} retry={() => void refetch()} />;
  return (
    <section
      aria-label="Needs attention"
      className="grid grid-cols-[minmax(0,1.9fr)_minmax(0,1fr)] rounded border border-line-strong bg-surface max-lg:grid-cols-1"
    >
      <div className="border-r p-4 max-lg:border-r-0 max-lg:border-b">
        <h2 className="mb-2 flex items-baseline justify-between">
          <span className="text-lead font-medium">
            {!data
              ? "Needs attention"
              : data.alerts_total === 0
                ? "Nothing is waiting for you"
                : `${plural(data.alerts_total, "serious alert")} without an owner`}
          </span>
          {data && data.alerts_total > data.alerts.length && (
            <Link className="link text-label" to="/alerts?severity=critical&severity=high&assigned=none">
              See all {data.alerts_total}
            </Link>
          )}
        </h2>
        {!data && [0, 1, 2].map((i) => <Skeleton key={i} className="my-3.5 h-3 w-4/5" />)}
        {data?.alerts_total === 0 && (
          <p className="text-table text-ink-2">
            Every critical and high alert has an owner.
            {summary?.last_resolved_at && (
              <>
                {" "}
                The last alert was resolved <Time at={summary.last_resolved_at} />.
              </>
            )}
          </p>
        )}
        <ul className="divide-y divide-line">
          {data?.alerts.map((alert) => (
            <WaitingAlert key={alert.id} alert={alert} />
          ))}
        </ul>
      </div>
      <div className="p-4">
        <h2 className="mb-2 text-table font-medium">Riskiest addresses</h2>
        {!data && [0, 1, 2].map((i) => <Skeleton key={i} className="my-3.5 h-3 w-4/5" />)}
        {data?.addresses.length === 0 && <p className="text-table text-ink-2">No address carries risk right now.</p>}
        <ul className="divide-y divide-line">
          {data?.addresses.map((ip) => (
            <RiskyAddress key={ip.ip} row={ip} />
          ))}
        </ul>
      </div>
    </section>
  );
}

function WaitingAlert({ alert }: { alert: Alert }) {
  const me = useMe();
  const assign = useAssign();
  const toast = useToast();
  return (
    <li className="flex h-10 items-center gap-3 text-table">
      <span className="w-20 shrink-0">
        <SeverityBadge severity={alert.severity} />
      </span>
      <Link to={`/alerts/${alert.id}`} className="min-w-0 flex-1 truncate hover:underline" title={alert.title}>
        {alert.title}
      </Link>
      <Time at={alert.last_seen} className="shrink-0 text-label text-ink-2 max-md:hidden" />
      <Button
        size="sm"
        busy={assign.isPending}
        onClick={() => {
          assign.mutate(
            { id: alert.id, userId: me.id },
            {
              onSuccess: () => {
                toast({ text: "The alert is now yours.", to: `/alerts/${alert.id}` });
              },
              onError: (e) => {
                toast({ text: messageOf(e) });
              },
            },
          );
        }}
      >
        Assign to me
      </Button>
    </li>
  );
}

function RiskyAddress({ row }: { row: IpRow }) {
  return (
    <li className="flex h-10 items-center gap-3 text-table">
      <Ip ip={row.ip} className="min-w-0 flex-1" />
      <RiskBar score={row.risk_score} />
      <Link to={`/ips/${encodeURIComponent(row.ip)}`} className="link text-label" aria-label={`Open ${row.ip}`}>
        Open
      </Link>
    </li>
  );
}
