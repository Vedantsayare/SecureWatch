import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { useLiveMessages } from "@/app/live";
import { useTitle } from "@/app/title";
import { DataTable } from "@/design/DataTable";
import { BucketTable, EventsChart, SeverityLegend } from "@/design/charts";
import { Segmented } from "@/design/filters";
import { EmptyState, ErrorState, Panel, Skeleton } from "@/design/states";
import { useActivity, useTimeline } from "@/lib/queries";
import type { EventRow } from "@/lib/types";

import {
  descriptionColumn,
  ipColumn,
  severityColumn,
  timeColumn,
  typeColumn,
  userColumn,
} from "../events/columns";
import { AlertBreakdown } from "./AlertBreakdown";
import { Attention } from "./Attention";
import { FigureStrip } from "./FigureStrip";
import { RecentAlerts } from "./RecentAlerts";
import { TopSources } from "./TopSources";

export default function OverviewPage() {
  useTitle("Overview");
  return (
    <div className="mx-auto max-w-[1360px] space-y-5">
      <Attention />
      <FigureStrip />
      <div className="grid grid-cols-[minmax(0,1.9fr)_minmax(0,1fr)] gap-5 max-lg:grid-cols-1">
        <EventsOverTime />
        <AlertBreakdown />
      </div>
      <div className="grid grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)] gap-5 max-lg:grid-cols-1">
        <RecentAlerts />
        <TopSources />
      </div>
      <RecentActivity />
    </div>
  );
}

const RANGES = [
  { value: "24", label: "24 h" },
  { value: "168", label: "7 days" },
  { value: "336", label: "14 days" },
] as const;

function EventsOverTime() {
  const [hours, setHours] = useState<(typeof RANGES)[number]["value"]>("24");
  const [asTable, setAsTable] = useState(false);
  const navigate = useNavigate();
  const { data, error, refetch } = useTimeline(Number(hours));
  return (
    <Panel title="Events over time" aside={<SeverityLegend />}>
      {error && !data ? (
        <ErrorState error={error} retry={() => void refetch()} />
      ) : !data ? (
        <Skeleton className="h-60 w-full" />
      ) : asTable ? (
        <BucketTable buckets={data.buckets} />
      ) : (
        <EventsChart
          buckets={data.buckets}
          minutes={data.bucket_minutes}
          onSelect={(from, to) => {
            navigate(`/events?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`);
          }}
        />
      )}
      <div className="mt-3 flex items-center justify-between">
        <Segmented label="Range" options={RANGES} value={hours} onChange={setHours} />
        <button
          type="button"
          className="link text-label"
          onClick={() => {
            setAsTable((on) => !on);
          }}
        >
          {asTable ? "Show as chart" : "Show as table"}
        </button>
      </div>
    </Panel>
  );
}

const COLUMNS = [severityColumn, timeColumn, typeColumn, ipColumn, descriptionColumn, userColumn];
const SHOWN = 10;

function RecentActivity() {
  const navigate = useNavigate();
  const { data, error, refetch } = useActivity();
  const [arrived, setArrived] = useState<EventRow[]>([]);
  useLiveMessages("event.batch", (message) => {
    const { events } = message as { events: EventRow[] };
    setArrived((list) => [...[...events].reverse(), ...list].slice(0, SHOWN));
  });
  const stored = data?.events ?? [];
  const fresh = new Set(arrived.map((e) => e.id));
  const rows = [...arrived, ...stored.filter((e) => !fresh.has(e.id))]
    .sort((a, b) => b.occurred_at.localeCompare(a.occurred_at) || b.id - a.id)
    .slice(0, SHOWN);
  return (
    <Panel
      flush
      title="Recent activity"
      aside={
        <button type="button" className="link" onClick={() => navigate("/live")}>
          Watch live
        </button>
      }
    >
      <DataTable
        label="Recent events"
        columns={COLUMNS}
        rows={data ? rows : undefined}
        rowId={(e) => String(e.id)}
        severity={(e) => e.severity}
        isNew={(e) => fresh.has(e.id)}
        onOpen={(e) => navigate(`/events/${String(e.id)}`)}
        error={error}
        retry={() => void refetch()}
        skeleton={SHOWN}
        empty={
          <EmptyState title="No events yet.">
            Connect a sensor under Sensors, and its events appear here as they arrive.
          </EmptyState>
        }
      />
    </Panel>
  );
}
