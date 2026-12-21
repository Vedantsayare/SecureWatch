import type { ColumnDef } from "@tanstack/react-table";
import { useCallback } from "react";
import { useNavigate } from "react-router-dom";

import { useTitle } from "@/app/title";
import { DataTable } from "@/design/DataTable";
import { SeverityBadge, StageTrack, StatusBadge } from "@/design/badges";
import { Ip, None, Time } from "@/design/data";
import { FilterBar, Pagination, SearchInput, Segmented } from "@/design/filters";
import { EmptyState } from "@/design/states";
import { useFilters } from "@/lib/filters";
import { number, statusLabel } from "@/lib/format";
import { useIncidents } from "@/lib/queries";
import { INCIDENT_STATUSES, type Incident, type IncidentStatus } from "@/lib/types";

const FILTERS = { q: "", status: ["open", "investigating"], page: "1" };
const PAGE_SIZE = 50;

const COLUMNS: ColumnDef<Incident>[] = [
  {
    id: "severity",
    header: "Severity",
    cell: ({ row }) => <SeverityBadge severity={row.original.severity} />,
    meta: { width: "104px" },
  },
  {
    id: "title",
    header: "Incident",
    cell: ({ row }) => (
      <span className="font-medium" title={row.original.summary}>
        {row.original.title}
      </span>
    ),
  },
  {
    id: "stage",
    header: "Stage reached",
    cell: ({ row }) => <StageTrack stage={row.original.stage} compact />,
    meta: { width: "168px" },
  },
  {
    id: "ip",
    header: "Main address",
    cell: ({ row }) => (row.original.primary_ip ? <Ip ip={row.original.primary_ip} /> : <None>Several</None>),
    meta: { width: "148px" },
  },
  {
    id: "alerts",
    header: "Alerts",
    cell: ({ row }) => number(row.original.alert_count),
    meta: { width: "64px", align: "right" },
  },
  {
    id: "last",
    header: "Last seen",
    cell: ({ row }) => <Time at={row.original.last_seen} />,
    meta: { width: "104px" },
  },
  {
    id: "status",
    header: "Status",
    cell: ({ row }) => <StatusBadge status={row.original.status} />,
    meta: { width: "116px", from: "lg" },
  },
  {
    id: "assignee",
    header: "Assignee",
    cell: ({ row }) => row.original.assignee?.username ?? <None>Nobody</None>,
    meta: { width: "104px", from: "lg" },
  },
];

type Tab = "active" | IncidentStatus | "all";
const TABS: Record<Tab, string[]> = {
  active: ["open", "investigating"],
  open: ["open"],
  investigating: ["investigating"],
  resolved: ["resolved"],
  all: [],
};

export default function IncidentsPage() {
  useTitle("Incidents");
  const navigate = useNavigate();
  const { values, set } = useFilters(FILTERS);
  const { data, error, refetch, isPlaceholderData } = useIncidents({ ...values, page_size: String(PAGE_SIZE) });
  const counts = data?.counts;
  const tab = (Object.keys(TABS) as Tab[]).find((t) => TABS[t].join() === values.status.join());
  const onSearch = useCallback(
    (q: string) => {
      set({ q });
    },
    [set],
  );
  return (
    <div className="space-y-4">
      <FilterBar>
        <Segmented<Tab | "">
          label="Status"
          value={tab ?? ""}
          onChange={(t) => {
            if (t) set({ status: TABS[t] });
          }}
          options={[
            { value: "active", label: "Active", count: counts && counts.open + counts.investigating },
            ...INCIDENT_STATUSES.map((s) => ({ value: s, label: statusLabel[s], count: counts?.[s] })),
            { value: "all", label: "All", count: counts && Object.values(counts).reduce((a, b) => a + b, 0) },
          ]}
        />
        <SearchInput
          hotkey
          label="Search incidents"
          placeholder="Search incidents"
          className="w-64"
          value={values.q}
          onChange={onSearch}
        />
      </FilterBar>
      <div className="rounded border bg-surface">
        <DataTable
          label="Incidents"
          columns={COLUMNS}
          rows={data?.items}
          rowId={(i) => i.id}
          severity={(i) => i.severity}
          onOpen={(i) => navigate(`/incidents/${i.id}`)}
          keys={{}}
          dimmed={isPlaceholderData}
          error={error}
          retry={() => void refetch()}
          empty={
            <EmptyState title={values.q ? "No incidents match." : "No incidents here."}>
              When two or more alerts share an address or a target within six hours, they are grouped into an incident.
            </EmptyState>
          }
        />
        {data && data.total > PAGE_SIZE && (
          <Pagination
            noun="incidents"
            page={Number(values.page)}
            pageSize={PAGE_SIZE}
            total={data.total}
            onChange={(page) => {
              set({ page: String(page) });
            }}
          />
        )}
      </div>
    </div>
  );
}
