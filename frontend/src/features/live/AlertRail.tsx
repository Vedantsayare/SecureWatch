import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { useLiveMessages, useLiveStatus } from "@/app/live";
import { SeverityBadge } from "@/design/badges";
import { cx } from "@/design/cx";
import { Time } from "@/design/data";
import { api } from "@/lib/api";
import type { Alert, AlertPage } from "@/lib/types";

const SHOWN = 12;

export function AlertRail() {
  const { status } = useLiveStatus();
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const fresh = useRef(new Set<string>());
  useEffect(() => {
    let stale = false;
    void api
      .get<AlertPage>("/alerts", { sort: "last_seen", page_size: SHOWN })
      .then((page) => {
        if (stale) return;
        setAlerts((list) => [...list, ...page.items.filter((a) => !list.some((x) => x.id === a.id))].slice(0, SHOWN));
      })
      .catch(() => undefined);
    return () => {
      stale = true;
    };
  }, []);
  const put = (data: unknown) => {
    const alert = data as Alert;
    setAlerts((list) => [alert, ...list.filter((a) => a.id !== alert.id)].slice(0, SHOWN));
  };
  useLiveMessages("alert.created", (data) => {
    fresh.current.add((data as Alert).id);
    put(data);
  });
  useLiveMessages("alert.updated", put);
  return (
    <aside aria-label="Alerts as they happen" className="flex min-h-0 flex-col max-lg:max-h-56">
      <h2 className="border-b border-line-strong pb-2 text-table font-medium">Raised by detection</h2>
      <ul className="min-h-0 flex-1 divide-y divide-line overflow-y-auto" data-testid="alert-rail">
        {alerts.map((a) => (
          <li key={a.id} className={cx("py-2.5", fresh.current.has(a.id) && "animate-new")}>
            <div className="flex items-center justify-between">
              <SeverityBadge severity={a.severity} />
              <Time at={a.last_seen} className="text-label text-ink-2" />
            </div>
            <Link to={`/alerts/${a.id}`} className="mt-0.5 block text-table break-words hover:underline">
              {a.title}
            </Link>
          </li>
        ))}
        {alerts.length === 0 && (
          <li className="py-3 text-table text-ink-2">
            {status === "live" ? "No alerts yet. Detection is watching." : "Waiting for the connection."}
          </li>
        )}
      </ul>
    </aside>
  );
}
