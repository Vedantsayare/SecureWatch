import { useCallback } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";

import { useTitle } from "@/app/title";
import { DataTable } from "@/design/DataTable";
import { Select } from "@/design/controls";
import { DateRange, FilterBar, MultiSelect, Pagination, SearchInput } from "@/design/filters";
import { EmptyState } from "@/design/states";
import { apiUrl } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { resolveFrom, severityLabel, typeLabel } from "@/lib/format";
import { useEvents } from "@/lib/queries";
import { EVENT_TYPES, type EventRow, type EventType, SEVERITIES, type Severity } from "@/lib/types";

import { SavedViews } from "../views/SavedViews";
import { EventDrawer } from "./EventDrawer";
import {
  endpointColumn,
  exactTimeColumn,
  ipColumn,
  plainDescriptionColumn,
  severityColumn,
  triageColumn,
  typeColumn,
  userColumn,
} from "./columns";

const EVENT_FILTERS = {
  q: "",
  severity: [] as string[],
  event_type: [] as string[],
  source_ip: "",
  username: "",
  from: "",
  to: "",
  triage_status: "",
  sort: "occurred_at",
  order: "desc",
  page: "1",
};
const PAGE_SIZE = 50;
const COLUMNS = [
  severityColumn,
  exactTimeColumn,
  typeColumn,
  ipColumn,
  plainDescriptionColumn,
  endpointColumn,
  userColumn,
  triageColumn,
];

export default function EventsPage() {
  useTitle("Events");
  const { id } = useParams();
  const navigate = useNavigate();
  const { search } = useLocation();
  const { values, set, reset, active } = useFilters(EVENT_FILTERS);
  const { data, error, refetch, isPlaceholderData } = useEvents({ ...values, page_size: String(PAGE_SIZE) });
  const { page: _page, ...exported } = values;
  const setSearch = useCallback((q: string) => { set({ q: q.trim() }); }, [set]);
  const setIp = useCallback((ip: string) => { set({ source_ip: ip.trim() }); }, [set]);
  const setUser = useCallback((username: string) => { set({ username: username.trim() }); }, [set]);

  return (
    <div className="space-y-4">
      <FilterBar onReset={active && reset}>
        <SearchInput
          hotkey
          label="Search descriptions"
          placeholder="Search descriptions"
          className="w-60"
          value={values.q}
          onChange={setSearch}
        />
        <MultiSelect
          label="Severity"
          options={SEVERITIES}
          value={values.severity as Severity[]}
          onChange={(severity) => {
            set({ severity });
          }}
          render={(s) => severityLabel[s]}
        />
        <MultiSelect
          label="Type"
          options={EVENT_TYPES}
          value={values.event_type as EventType[]}
          onChange={(event_type) => {
            set({ event_type });
          }}
          render={(t) => typeLabel[t]}
        />
        <DateRange from={values.from} to={values.to} onChange={set} />
        <SearchInput
          mono
          label="Source IP or network"
          placeholder="IP or CIDR"
          className="w-40"
          value={values.source_ip}
          onChange={setIp}
        />
        <SearchInput label="User" placeholder="User" className="w-32" value={values.username} onChange={setUser} />
        <Select
          aria-label="Triage"
          value={values.triage_status}
          onChange={(e) => {
            set({ triage_status: e.target.value });
          }}
        >
          <option value="">Any triage</option>
          <option value="new">New</option>
          <option value="reviewed">Reviewed</option>
          <option value="dismissed">Dismissed</option>
        </Select>
        <SavedViews page="events" />
        <a
          className="link ml-auto text-table"
          href={apiUrl("/events/export.csv", { ...exported, from: resolveFrom(values.from) })}
          download
        >
          Export CSV
        </a>
      </FilterBar>
      <div className="rounded border bg-surface">
        <DataTable<EventRow>
          label="Events"
          columns={COLUMNS}
          rows={data?.items}
          rowId={(e) => String(e.id)}
          severity={(e) => e.severity}
          selected={id}
          onOpen={(e) => {
            navigate(`/events/${String(e.id)}${search}`);
          }}
          dimmed={isPlaceholderData}
          keys={{}}
          sort={{
            key: values.sort,
            order: values.order,
            onChange: (sort, order) => {
              set({ sort, order });
            },
          }}
          error={error}
          retry={() => void refetch()}
          skeleton={16}
          empty={
            active ? (
              <EmptyState title="No events match these filters.">
                <button type="button" className="link" onClick={reset}>
                  Clear the filters
                </button>{" "}
                to see everything.
              </EmptyState>
            ) : (
              <EmptyState title="No events yet.">They appear here as soon as a sensor sends them.</EmptyState>
            )
          }
        />
        {data && data.total > 0 && (
          <Pagination
            noun="events"
            page={Number(values.page)}
            pageSize={PAGE_SIZE}
            total={data.total}
            onChange={(page) => {
              set({ page: String(page) });
            }}
          />
        )}
      </div>
      {id && (
        <EventDrawer
          key={id}
          id={id}
          onClose={() => {
            navigate(`/events${search}`);
          }}
        />
      )}
    </div>
  );
}
