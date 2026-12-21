import type { ReactNode } from "react";
import { useParams } from "react-router-dom";

import { useTitle } from "@/app/title";
import { SeverityBadge, StageTrack, StatusBadge } from "@/design/badges";
import { Select } from "@/design/controls";
import { Ip, KeyValue, None, Time } from "@/design/data";
import { ErrorState, Panel, SkeletonRows } from "@/design/states";
import { useToast } from "@/design/toast";
import { apiUrl, messageOf } from "@/lib/api";
import { duration, number, plural, stageLabel, statusLabel } from "@/lib/format";
import { useIncident, usePatchIncident, usePeople } from "@/lib/queries";
import { INCIDENT_STATUSES, type IncidentDetail, type IncidentStatus, type Stage } from "@/lib/types";

import { AlertList } from "../alerts/AlertList";
import { Timeline } from "../alerts/Timeline";

export default function IncidentPage() {
  const { id = "" } = useParams();
  const { data, error, refetch } = useIncident(id);
  useTitle(data?.title ?? "Incident");
  if (error && !data) return <ErrorState error={error} retry={() => void refetch()} />;
  if (!data) return <SkeletonRows rows={10} />;
  return <Detail incident={data} />;
}

function Detail({ incident }: { incident: IncidentDetail }) {
  const minutes = (Date.parse(incident.last_seen) - Date.parse(incident.first_seen)) / 60000;
  return (
    <div className="mx-auto max-w-[1360px] space-y-5">
      <header className="flex items-start gap-6 max-lg:flex-col">
        <div className="min-w-0 flex-1">
          <div className="mb-1.5 flex items-center gap-3">
            <SeverityBadge severity={incident.severity} tint />
            <StatusBadge status={incident.status} />
            <span className="text-label text-ink-2">
              {plural(incident.alert_count, "alert")} from {plural(incident.event_count, "event")} over{" "}
              {duration(minutes)}
            </span>
          </div>
          <p className="max-w-3xl text-lead leading-6">{incident.summary}</p>
        </div>
        <a
          className="inline-flex h-8 shrink-0 items-center rounded border border-line-strong bg-surface px-3 text-table font-medium hover:border-ink-2"
          href={apiUrl(`/incidents/${incident.id}/report.md`)}
          download
        >
          Export report
        </a>
      </header>
      <section aria-label="Stage" className="rounded border bg-surface p-4">
        <StageTrack stage={incident.stage} />
      </section>
      <div className="grid grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)] items-start gap-5 max-lg:grid-cols-1">
        <div className="space-y-5">
          <Panel title="What happened" aside="Oldest first">
            <Timeline entries={incident.timeline} />
          </Panel>
          <Panel flush title="Alerts in this incident" aside={number(incident.alerts.length)}>
            <AlertList alerts={incident.alerts} />
          </Panel>
        </div>
        <div className="space-y-5">
          <Panel title="Handling">
            <Handling incident={incident} />
          </Panel>
          <Panel title="Affected">
            <KeyValue
              rows={[
                ["Addresses", <List key="a" items={incident.addresses} render={(ip) => <Ip ip={ip} />} />],
                ["Users", <List key="u" items={incident.usernames} render={(u) => u} />],
                [
                  "Endpoints",
                  <List key="e" items={incident.endpoints} render={(e) => <span className="num break-all">{e}</span>} />,
                ],
                ["First seen", <Time key="f" at={incident.first_seen} exact />],
                ["Last seen", <Time key="l" at={incident.last_seen} exact />],
              ]}
            />
          </Panel>
        </div>
      </div>
    </div>
  );
}

const SHOWN = 8;

function List({ items, render }: { items: string[]; render: (item: string) => ReactNode }) {
  if (items.length === 0) return <None />;
  return (
    <ul>
      {items.slice(0, SHOWN).map((item) => (
        <li key={item}>{render(item)}</li>
      ))}
      {items.length > SHOWN && <li className="text-ink-2">and {items.length - SHOWN} more</li>}
    </ul>
  );
}

function Handling({ incident }: { incident: IncidentDetail }) {
  const people = usePeople();
  const patch = usePatchIncident();
  const toast = useToast();
  const save = (change: { status?: IncidentStatus; stage?: Stage; assigned_to?: string | null }) => {
    patch.mutate(
      { id: incident.id, ...change },
      {
        onError: (e) => {
          toast({ text: messageOf(e) });
        },
      },
    );
  };
  return (
    <div className="grid grid-cols-[132px_minmax(0,1fr)] items-center gap-y-2 text-table">
      <span className="text-ink-2">Status</span>
      <Select
        aria-label="Status"
        value={incident.status}
        onChange={(e) => {
          save({ status: e.target.value as IncidentStatus });
        }}
      >
        {INCIDENT_STATUSES.map((s) => (
          <option key={s} value={s}>
            {statusLabel[s]}
          </option>
        ))}
      </Select>
      <span className="text-ink-2">Assignee</span>
      <Select
        aria-label="Assignee"
        value={incident.assigned_to ?? ""}
        onChange={(e) => {
          save({ assigned_to: e.target.value || null });
        }}
      >
        <option value="">Nobody</option>
        {people.data?.map((p) => (
          <option key={p.id} value={p.id}>
            {p.full_name || p.username}
          </option>
        ))}
      </Select>
      <span className="text-ink-2">Stage</span>
      <Select
        aria-label="Stage"
        value={incident.stage}
        onChange={(e) => {
          save({ stage: e.target.value as Stage });
        }}
      >
        {(Object.keys(stageLabel) as Stage[]).map((s) => (
          <option key={s} value={s}>
            {stageLabel[s]}
          </option>
        ))}
      </Select>
    </div>
  );
}
