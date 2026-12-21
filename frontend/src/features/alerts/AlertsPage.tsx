import type { ColumnDef } from "@tanstack/react-table";
import { useCallback, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";

import { useMe } from "@/app/auth";
import { useTitle } from "@/app/title";
import { DataTable } from "@/design/DataTable";
import { SeverityBadge, StatusBadge } from "@/design/badges";
import { Select } from "@/design/controls";
import { Ip, None, Time } from "@/design/data";
import { FilterBar, MultiSelect, Pagination, SearchInput, Segmented } from "@/design/filters";
import { EmptyState } from "@/design/states";
import { useToast } from "@/design/toast";
import { messageOf } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { number, ruleLabel, severityLabel, statusLabel } from "@/lib/format";
import { useAlerts, useAssign, useSummary } from "@/lib/queries";
import { ALERT_STATUSES, type Alert, type AlertStatus, SEVERITIES, type Severity } from "@/lib/types";

import { SavedViews } from "../views/SavedViews";
import { AlertDrawer } from "./AlertDrawer";
import { CloseAlert } from "./CloseAlert";

export const ALERT_FILTERS = {
  q: "",
  status: ["open", "investigating"],
  severity: [] as string[],
  rule_key: [] as string[],
  source_ip: "",
  assigned: "",
  sort: "last_seen",
  order: "desc",
  page: "1",
};
const PAGE_SIZE = 50;

const COLUMNS: ColumnDef<Alert>[] = [
  {
    id: "severity",
    header: "Severity",
    cell: ({ row }) => <SeverityBadge severity={row.original.severity} />,
    meta: { width: "104px", sort: "severity" },
  },
  {
    id: "title",
    header: "Alert",
    cell: ({ row }) => (
      <span title={row.original.title} className="font-medium">
        {row.original.title}
      </span>
    ),
  },
  {
    id: "ip",
    header: "Source IP",
    cell: ({ row }) => (row.original.source_ip ? <Ip ip={row.original.source_ip} /> : <None>Several</None>),
    meta: { width: "148px" },
  },
  {
    id: "rule",
    header: "Rule",
    cell: ({ row }) => <span className="text-ink-2">{ruleLabel[row.original.rule_key] ?? row.original.rule_key}</span>,
    meta: { width: "158px", from: "xl" },
  },
  {
    id: "events",
    header: "Events",
    cell: ({ row }) => number(row.original.event_count),
    meta: { width: "72px", align: "right", sort: "event_count" },
  },
  {
    id: "first",
    header: "First seen",
    cell: ({ row }) => <Time at={row.original.first_seen} className="text-ink-2" />,
    meta: { width: "104px", from: "xl", sort: "first_seen" },
  },
  {
    id: "last",
    header: "Last seen",
    cell: ({ row }) => <Time at={row.original.last_seen} />,
    meta: { width: "104px", sort: "last_seen" },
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

type Tab = "active" | AlertStatus | "all";
const TABS: Record<Tab, string[]> = {
  active: ["open", "investigating"],
  open: ["open"],
  investigating: ["investigating"],
  resolved: ["resolved"],
  false_positive: ["false_positive"],
  all: [],
};

export default function AlertsPage() {
  useTitle("Alerts");
  const { id } = useParams();
  const navigate = useNavigate();
  const { search } = useLocation();
  const me = useMe();
  const toast = useToast();
  const assign = useAssign();
  const [closing, setClosing] = useState<Alert | null>(null);
  const { values, set, reset, active } = useFilters(ALERT_FILTERS);
  const { data, error, refetch, isPlaceholderData } = useAlerts({ ...values, page_size: String(PAGE_SIZE) });
  const lastResolved = useSummary().data?.last_resolved_at;

  const open = (alert: Alert) => {
    navigate(`/alerts/${alert.id}${search}`);
  };
  const tab = (Object.keys(TABS) as Tab[]).find((t) => TABS[t].join() === values.status.join());
  const counts = data?.counts;
  const total = counts && ALERT_STATUSES.reduce((sum, s) => sum + counts[s], 0);
  const onSearch = useCallback(
    (q: string) => {
      set({ q });
    },
    [set],
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <Segmented<Tab | "">
          label="Status"
          value={tab ?? ""}
          onChange={(t) => {
            if (t) set({ status: TABS[t] });
          }}
          options={[
            { value: "active", label: "Active", count: counts && counts.open + counts.investigating },
            ...ALERT_STATUSES.map((s) => ({ value: s, label: statusLabel[s], count: counts?.[s] })),
            { value: "all", label: "All", count: total },
          ]}
        />
        <p className="ml-auto text-label text-ink-2 max-lg:hidden">
          <Keys k="j" /> <Keys k="k" /> move <Keys k="Enter" /> open <Keys k="a" /> assign to me <Keys k="r" /> resolve
        </p>
      </div>
      <FilterBar onReset={active && reset}>
        <SearchInput
          hotkey
          label="Search alerts"
          placeholder="Search title, address or user"
          className="w-64"
          value={values.q}
          onChange={onSearch}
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
          label="Rule"
          options={Object.keys(ruleLabel)}
          value={values.rule_key}
          onChange={(rule_key) => {
            set({ rule_key });
          }}
          render={(r) => ruleLabel[r] ?? r}
        />
        <Select
          aria-label="Assignee"
          value={values.assigned}
          onChange={(e) => {
            set({ assigned: e.target.value });
          }}
        >
          <option value="">Any assignee</option>
          <option value="me">Assigned to me</option>
          <option value="none">Unassigned</option>
        </Select>
        {values.source_ip && (
          <span className="text-table">
            From <span className="num">{values.source_ip}</span>
          </span>
        )}
        <SavedViews page="alerts" />
      </FilterBar>
      <div className="rounded border bg-surface">
        <DataTable
          label="Alerts"
          columns={COLUMNS}
          rows={data?.items}
          rowId={(a) => a.id}
          severity={(a) => a.severity}
          selected={id}
          onOpen={open}
          dimmed={isPlaceholderData}
          sort={{
            key: values.sort,
            order: values.order,
            onChange: (sort, order) => {
              set({ sort, order });
            },
          }}
          keys={{
            a: (alert) => {
              assign.mutate(
                { id: alert.id, userId: me.id },
                {
                  onSuccess: () => {
                    toast({ text: `Assigned to you: ${alert.title}` });
                  },
                  onError: (e) => {
                    toast({ text: messageOf(e) });
                  },
                },
              );
            },
            r: (alert) => {
              if (alert.status !== "resolved") setClosing(alert);
            },
          }}
          error={error}
          retry={() => void refetch()}
          empty={
            active ? (
              <EmptyState title="No alerts match these filters.">
                <button type="button" className="link" onClick={reset}>
                  Clear the filters
                </button>{" "}
                to see all active alerts.
              </EmptyState>
            ) : (
              <EmptyState title="No open alerts.">
                {lastResolved && (
                  <>
                    The last one was resolved <Time at={lastResolved} />.{" "}
                  </>
                )}
                <Link className="link" to="/alerts?status=">
                  See the history
                </Link>
              </EmptyState>
            )
          }
        />
        {data && data.total > 0 && (
          <Pagination
            noun="alerts"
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
        <AlertDrawer
          key={id}
          id={id}
          onClose={() => {
            navigate(`/alerts${search}`);
          }}
        />
      )}
      {closing && (
        <CloseAlert
          alert={closing}
          status="resolved"
          onClose={() => {
            setClosing(null);
          }}
        />
      )}
    </div>
  );
}

function Keys({ k }: { k: string }) {
  return <kbd className="num ml-2 rounded border bg-surface px-1 text-th text-ink">{k}</kbd>;
}
