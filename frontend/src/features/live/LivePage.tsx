import { Pause, Play } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { useLiveMessages } from "@/app/live";
import { useTitle } from "@/app/title";
import { DataTable } from "@/design/DataTable";
import { SeverityBadge } from "@/design/badges";
import { Sparkline } from "@/design/charts";
import { Button } from "@/design/controls";
import { cx } from "@/design/cx";
import { MultiSelect } from "@/design/filters";
import { EmptyState } from "@/design/states";
import { api } from "@/lib/api";
import { number, typeLabel } from "@/lib/format";
import { EVENT_TYPES, type EventRow, type EventType, type Page, SEVERITIES, type Severity } from "@/lib/types";

import {
  clockColumn,
  descriptionColumn,
  ipColumn,
  severityColumn,
  typeColumn,
  userColumn,
} from "../events/columns";
import { AlertRail } from "./AlertRail";

/** Rows kept in memory, rows drawn, and seconds shown in the rate line. */
const KEEP = 400;
const DRAW = 100;
const SECONDS = 48;
const COLUMNS = [severityColumn, clockColumn, typeColumn, ipColumn, descriptionColumn, userColumn];

function merge(fresh: EventRow[], list: EventRow[]): EventRow[] {
  const known = new Set(fresh.map((e) => e.id));
  return [...fresh, ...list.filter((e) => !known.has(e.id))].sort((a, b) => b.id - a.id).slice(0, KEEP);
}

export default function LivePage() {
  useTitle("Live");
  const navigate = useNavigate();
  const [events, setEvents] = useState<EventRow[] | null>(null);
  const [held, setHeld] = useState<EventRow[]>([]);
  const [paused, setPaused] = useState(false);
  const [severity, setSeverity] = useState<Severity[]>([]);
  const [types, setTypes] = useState<EventType[]>([]);
  const arrived = useRef(new Set<number>());
  const received = useRef(0);

  useEffect(() => {
    let stale = false;
    void api
      .get<Page<EventRow>>("/events", { page_size: 60 })
      .then((page) => {
        if (!stale) setEvents((list) => merge(list ?? [], page.items));
      })
      .catch(() => {
        if (!stale) setEvents((list) => list ?? []);
      });
    return () => {
      stale = true;
    };
  }, []);

  useLiveMessages("event.batch", (message) => {
    const fresh = (message as { events: EventRow[] }).events;
    received.current += fresh.length;
    for (const e of fresh) arrived.current.add(e.id);
    if (paused) setHeld((list) => merge(fresh, list));
    else setEvents((list) => merge(fresh, list ?? []));
  });

  const resume = () => {
    setEvents((list) => merge(held, list ?? []));
    setHeld([]);
    setPaused(false);
  };
  const matches = (e: EventRow) =>
    (severity.length === 0 || severity.includes(e.severity)) && (types.length === 0 || types.includes(e.event_type));
  const rows = events?.filter(matches).slice(0, DRAW);
  const waiting = held.filter(matches).length;

  return (
    <div className="flex h-full flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant={paused ? "primary" : "default"}
          className="w-24"
          onClick={() => {
            if (paused) resume();
            else setPaused(true);
          }}
        >
          {paused ? <Play size={14} /> : <Pause size={14} />}
          {paused ? "Resume" : "Pause"}
        </Button>
        <span className="mx-1 h-5 border-l border-line-strong" aria-hidden="true" />
        {SEVERITIES.map((s) => (
          <button
            key={s}
            type="button"
            aria-pressed={severity.includes(s)}
            onClick={() => {
              setSeverity((list) => (list.includes(s) ? list.filter((x) => x !== s) : [...list, s]));
            }}
            className={cx(
              "inline-flex h-8 items-center rounded border bg-surface px-2.5",
              severity.includes(s) ? "border-ink-2" : "border-line hover:border-line-strong",
            )}
          >
            <SeverityBadge severity={s} />
          </button>
        ))}
        <MultiSelect label="Type" options={EVENT_TYPES} value={types} onChange={setTypes} render={(t) => typeLabel[t]} />
        <Rate received={received} />
      </div>
      <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_272px] gap-5 max-lg:grid-cols-1 max-lg:grid-rows-[minmax(0,1fr)_auto]">
        <section aria-label="Incoming events" className="relative min-h-0 overflow-y-auto rounded border bg-surface">
          {paused && waiting > 0 && (
            <button
              type="button"
              onClick={resume}
              className="sticky top-0 z-20 block h-8 w-full border-b bg-accent-tint text-label font-medium text-accent"
            >
              {number(waiting)} new
            </button>
          )}
          <DataTable
            label="Incoming events"
            columns={COLUMNS}
            rows={rows}
            rowId={(e) => String(e.id)}
            severity={(e) => e.severity}
            isNew={(e) => arrived.current.has(e.id)}
            onOpen={(e) => navigate(`/events/${String(e.id)}`)}
            skeleton={18}
            empty={
              <EmptyState title={severity.length || types.length ? "Nothing matches yet." : "Waiting for the first event."}>
                New events appear at the top the moment a sensor sends them.
              </EmptyState>
            }
          />
        </section>
        <AlertRail />
      </div>
    </div>
  );
}

/** Its own component, so the tick each second redraws the line and not the table. */
function Rate({ received }: { received: { current: number } }) {
  const [values, setValues] = useState(() => new Array<number>(SECONDS).fill(0));
  useEffect(() => {
    const timer = setInterval(() => {
      const count = received.current;
      received.current = 0;
      setValues((list) => [...list.slice(1), count]);
    }, 1000);
    return () => {
      clearInterval(timer);
    };
  }, [received]);
  const recent = values.slice(-10).reduce((sum, n) => sum + n, 0) / 10;
  return (
    <span className="ml-auto flex items-center gap-3 text-label text-ink-2">
      <Sparkline values={values} label={`Events per second over the last ${String(SECONDS)} seconds`} />
      <span className="whitespace-nowrap">
        <span className="num text-ink">{recent.toFixed(1)}</span> per second
      </span>
    </span>
  );
}
