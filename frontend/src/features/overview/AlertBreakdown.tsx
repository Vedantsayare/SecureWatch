import { Link } from "react-router-dom";

import { FILL, SeverityMark } from "@/design/badges";
import { StackedBar } from "@/design/charts";
import { cx } from "@/design/cx";
import { ErrorState, Panel, Skeleton } from "@/design/states";
import { number, severityLabel, statusLabel } from "@/lib/format";
import { useSummary } from "@/lib/queries";
import { ALERT_STATUSES, type AlertStatus, SEVERITIES } from "@/lib/types";

const STATUS_FILL: Record<AlertStatus, string> = {
  open: "bg-ink",
  investigating: "bg-investigating/60",
  resolved: "bg-resolved/50",
  false_positive: "bg-line-strong",
};

export function AlertBreakdown() {
  const { data, error, refetch } = useSummary();
  return (
    <Panel title="Alerts by severity" aside="Open and investigating">
      {error && !data ? (
        <ErrorState error={error} retry={() => void refetch()} />
      ) : !data ? (
        <Skeleton className="h-52 w-full" />
      ) : (
        <>
          <ul className="space-y-1">
            {SEVERITIES.map((s) => {
              const value = data.alerts_by_severity[s];
              const max = Math.max(1, ...Object.values(data.alerts_by_severity));
              return (
                <li key={s}>
                  <Link
                    to={`/alerts?severity=${s}`}
                    className="-mx-1.5 flex h-8 items-center gap-2 rounded px-1.5 text-table hover:bg-hover"
                  >
                    <SeverityMark severity={s} />
                    <span className="w-16">{severityLabel[s]}</span>
                    <span className="flex-1">
                      <span
                        className={cx("block h-3", FILL[s], value === 0 && "invisible")}
                        style={{ width: `${(value / max) * 100}%` }}
                      />
                    </span>
                    <span className="num w-10 text-right">{number(value)}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
          <h3 className="mt-5 mb-2 border-t pt-4 text-table font-medium">Alert status</h3>
          <StackedBar
            label={ALERT_STATUSES.map((s) => `${statusLabel[s]} ${String(data.alerts_by_status[s])}`).join(", ")}
            parts={ALERT_STATUSES.map((s) => ({ key: s, value: data.alerts_by_status[s], className: STATUS_FILL[s] }))}
          />
          <ul className="mt-2.5 grid grid-cols-2 gap-x-6 gap-y-0.5 text-label">
            {ALERT_STATUSES.map((s) => (
              <li key={s}>
                <Link to={`/alerts?status=${s}`} className="flex items-center gap-1.5 hover:underline">
                  <span aria-hidden="true" className={cx("size-2", STATUS_FILL[s])} />
                  <span className="flex-1">{statusLabel[s]}</span>
                  <span className="num">{number(data.alerts_by_status[s])}</span>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </Panel>
  );
}
