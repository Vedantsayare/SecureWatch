import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { useTitle } from "@/app/title";
import { RiskBar, SeverityMark, StatusBadge } from "@/design/badges";
import { Columns } from "@/design/charts";
import { Button, FormError, Textarea } from "@/design/controls";
import { Ip, KeyValue, None, Time } from "@/design/data";
import { Confirm } from "@/design/overlays";
import { ErrorState, Panel, SkeletonRows } from "@/design/states";
import { api, messageOf } from "@/lib/api";
import { number, plural, typeLabel } from "@/lib/format";
import { useAction, useIp } from "@/lib/queries";
import type { EventType, IpDetail } from "@/lib/types";

import { AlertList } from "../alerts/AlertList";
import { WatchDialog } from "./WatchDialog";

export default function IpPage() {
  const { ip = "" } = useParams();
  const { data, error, refetch } = useIp(ip);
  useTitle("Address");
  if (error && !data) return <ErrorState error={error} retry={() => void refetch()} />;
  if (!data) return <SkeletonRows rows={10} />;
  return <Profile key={data.ip} data={data} />;
}

function Profile({ data }: { data: IpDetail }) {
  const query = `source_ip=${encodeURIComponent(data.ip)}`;
  const types = Object.entries(data.event_types).sort(([, a], [, b]) => b - a) as [EventType, number][];
  const top = Math.max(1, ...types.map(([, n]) => n));
  return (
    <div className="mx-auto max-w-[1360px] space-y-5">
      <header className="flex flex-wrap items-center gap-x-8 gap-y-3">
        <Ip ip={data.ip} link={false} className="[&>.num]:text-title" />
        <span className="flex items-center gap-2 text-table">
          <span className="text-ink-2">Risk</span>
          <RiskBar score={data.risk_score} />
        </span>
        <WatchActions data={data} />
      </header>
      <div className="grid grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)] items-start gap-5 max-lg:grid-cols-1">
        <div className="space-y-5">
          <Panel
            title="Events over time"
            aside={
              <Link className="link" to={`/events?${query}`}>
                All {plural(data.event_count, "event")}
              </Link>
            }
          >
            <Columns points={data.timeline} noun="events" />
          </Panel>
          <Panel
            flush
            title="Alerts"
            aside={
              <Link className="link" to={`/alerts?${query}&status=`}>
                All {plural(data.alert_count, "alert")}
              </Link>
            }
          >
            {data.alerts.length ? (
              <AlertList alerts={data.alerts} />
            ) : (
              <p className="px-4 py-5 text-table text-ink-2">This address has not raised an alert.</p>
            )}
          </Panel>
          {data.incidents.length > 0 && (
            <Panel flush title="Incidents">
              <ul className="divide-y divide-line">
                {data.incidents.map((i) => (
                  <li key={i.id} className="flex h-9 items-center gap-3 px-4 text-table">
                    <SeverityMark severity={i.severity} />
                    <Link to={`/incidents/${i.id}`} className="min-w-0 flex-1 truncate hover:underline">
                      {i.title}
                    </Link>
                    <StatusBadge status={i.status} />
                  </li>
                ))}
              </ul>
            </Panel>
          )}
        </div>
        <div className="space-y-5">
          <Panel title="Profile">
            <KeyValue
              rows={[
                ["Country", data.country_code ?? <None>Unknown</None>],
                ["Network", data.asn ? <span className="num">AS{data.asn}</span> : <None>Unknown</None>],
                ["First seen", data.first_seen && <Time at={data.first_seen} exact />],
                ["Last seen", data.last_seen && <Time at={data.last_seen} exact />],
                ["Last 24 h", plural(data.events_24h, "event")],
                ["Users tried", data.usernames.length ? data.usernames.join(", ") : <None />],
              ]}
            />
          </Panel>
          <Panel title="Kinds of events">
            {types.length === 0 && <None />}
            <ul>
              {types.map(([type, count]) => (
                <li key={type}>
                  <Link
                    to={`/events?${query}&event_type=${type}`}
                    className="-mx-1.5 flex h-7 items-center gap-2 rounded px-1.5 text-table hover:bg-hover"
                  >
                    <span className="w-28 truncate">{typeLabel[type]}</span>
                    <span className="flex-1">
                      <span className="block h-2 bg-ink-3" style={{ width: `${(count / top) * 100}%` }} />
                    </span>
                    <span className="num w-12 text-right">{number(count)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </Panel>
          <Panel title="Notes">
            <Notes ip={data.ip} saved={data.notes ?? ""} />
          </Panel>
        </div>
      </div>
    </div>
  );
}

function WatchActions({ data }: { data: IpDetail }) {
  const [dialog, setDialog] = useState<"watch" | "remove" | null>(null);
  const remove = useAction(
    () => api.delete(`/watchlist/${encodeURIComponent(data.ip)}`),
    ["ip", "ips", "alert", "dashboard"],
  );
  const close = () => {
    setDialog(null);
  };
  return (
    <>
      <span className="min-w-0 flex-1 text-table text-ink-2">
        {data.watchlisted && (
          <>
            {data.blocked ? "Watched and on the blocklist" : "Watched"}
            {data.watch_expires_at && (
              <>
                , ends <Time at={data.watch_expires_at} />
              </>
            )}
            : {data.watch_reason}
          </>
        )}
      </span>
      <span className="flex gap-2">
        <Button
          onClick={() => {
            setDialog("watch");
          }}
        >
          {data.watchlisted ? "Change watch" : "Add to watchlist"}
        </Button>
        {data.watchlisted && (
          <Button
            variant="danger"
            onClick={() => {
              setDialog("remove");
            }}
          >
            Stop watching
          </Button>
        )}
      </span>
      {dialog === "watch" && <WatchDialog ip={data.ip} current={data} onClose={close} />}
      {dialog === "remove" && (
        <Confirm
          title="Stop watching this address?"
          action="Stop watching"
          onConfirm={() => remove.mutateAsync(undefined)}
          onClose={close}
        >
          Events from {data.ip} no longer raise an alert by themselves
          {data.blocked && ", and it leaves the blocklist feed"}.
        </Confirm>
      )}
    </>
  );
}

function Notes({ ip, saved }: { ip: string; saved: string }) {
  const [text, setText] = useState(saved);
  const save = useAction((notes: string) => api.patch(`/ips/${encodeURIComponent(ip)}`, { notes }), ["ip"]);
  return (
    <form
      className="space-y-2"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(text.trim());
      }}
    >
      <Textarea
        aria-label="Notes about this address"
        placeholder="Who owns it, what was agreed, whom to call"
        maxLength={4000}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
        }}
      />
      {save.error && <FormError>{messageOf(save.error)}</FormError>}
      <Button type="submit" size="sm" disabled={text.trim() === saved} busy={save.isPending}>
        Save notes
      </Button>
    </form>
  );
}
