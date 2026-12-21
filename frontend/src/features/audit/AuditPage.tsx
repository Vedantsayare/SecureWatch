import { useQuery, keepPreviousData } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";

import { useTitle } from "@/app/title";
import { DataTable } from "@/design/DataTable";
import { Select } from "@/design/controls";
import { cx } from "@/design/cx";
import { KeyValue, None, Payload, Time } from "@/design/data";
import { DateRange, FilterBar, Pagination, SearchInput } from "@/design/filters";
import { Drawer } from "@/design/overlays";
import { EmptyState } from "@/design/states";
import { api, apiUrl } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { resolveFrom } from "@/lib/format";
import type { AuditEntry, Page } from "@/lib/types";

const FILTERS = { actor: "", action: "", outcome: "", from: "", to: "", page: "1", entry: "" };
const PAGE_SIZE = 50;

/** Prefixes of the action names, in the words of the product. */
const ACTIONS: [string, string][] = [
  ["auth.", "Sign-in and security"],
  ["session.", "Sessions"],
  ["alert.", "Alerts"],
  ["incident.", "Incidents"],
  ["event.", "Events"],
  ["rule.", "Detection rules"],
  ["watchlist.", "Watchlist"],
  ["channel.", "Notification channels"],
  ["sensor.", "Sensors"],
  ["user.", "Users"],
  ["export.", "Exports"],
  ["settings.", "Settings"],
];

const COLUMNS: ColumnDef<AuditEntry>[] = [
  {
    id: "time",
    header: "Time",
    cell: ({ row }) => <Time at={row.original.occurred_at} exact />,
    meta: { width: "184px" },
  },
  {
    id: "actor",
    header: "Who",
    cell: ({ row }) => row.original.actor_username ?? <None>System</None>,
    meta: { width: "128px" },
  },
  {
    id: "action",
    header: "Action",
    cell: ({ row }) => <span className="num">{row.original.action}</span>,
    meta: { width: "184px" },
  },
  {
    id: "outcome",
    header: "Outcome",
    cell: ({ row }) => <Outcome value={row.original.outcome} />,
    meta: { width: "88px" },
  },
  {
    id: "details",
    header: "Details",
    cell: ({ row }) => <span className="text-ink-2">{summarize(row.original)}</span>,
  },
  {
    id: "ip",
    header: "From",
    cell: ({ row }) => <span className="num">{row.original.source_ip ?? "–"}</span>,
    meta: { width: "136px", from: "lg" },
  },
];

function Outcome({ value }: { value: AuditEntry["outcome"] }) {
  const failed = value === "failure";
  return <span className={cx("text-label", failed && "font-medium text-critical")}>{failed ? "Refused" : "Done"}</span>;
}

/** One line for the table: "status: open → resolved". */
export function summarize(entry: AuditEntry): string {
  const { before, after, ...rest } = (entry.details ?? {}) as {
    before?: Record<string, unknown>;
    after?: Record<string, unknown>;
  } & Record<string, unknown>;
  const show = (v: unknown) => (v === null || v === undefined || v === "" ? "none" : typeof v === "object" ? JSON.stringify(v) : String(v));
  const changes = Object.keys(after ?? {}).map((k) => `${k}: ${show(before?.[k])} → ${show(after?.[k])}`);
  const others = Object.entries(rest).map(([k, v]) => `${k}: ${show(v)}`);
  return [...changes, ...others].join(", ") || (entry.target_type ? `${entry.target_type} ${entry.target_id ?? ""}` : "");
}

export default function AuditPage() {
  useTitle("Audit log");
  const [params] = useSearchParams();
  const { values, set, reset, active } = useFilters(FILTERS);
  const { entry: _entry, page, ...filters } = values;
  const { data, error, refetch, isPlaceholderData } = useQuery({
    queryKey: ["audit", filters, page],
    queryFn: () =>
      api.get<Page<AuditEntry>>("/audit", { ...filters, from: resolveFrom(filters.from), page, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
  });
  const selected = data?.items.find((e) => String(e.id) === params.get("entry"));
  const onActor = useCallback(
    (actor: string) => {
      set({ actor: actor.trim() });
    },
    [set],
  );
  return (
    <div className="space-y-4">
      <FilterBar onReset={active && reset}>
        <SearchInput
          hotkey
          label="Who"
          placeholder="Username"
          className="w-48"
          value={values.actor}
          onChange={onActor}
        />
        <Select
          aria-label="Action"
          value={values.action}
          onChange={(e) => {
            set({ action: e.target.value });
          }}
        >
          <option value="">Any action</option>
          {ACTIONS.map(([prefix, label]) => (
            <option key={prefix} value={prefix}>
              {label}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Outcome"
          value={values.outcome}
          onChange={(e) => {
            set({ outcome: e.target.value });
          }}
        >
          <option value="">Any outcome</option>
          <option value="success">Done</option>
          <option value="failure">Refused</option>
        </Select>
        <DateRange from={values.from} to={values.to} onChange={set} />
        <a
          className="link ml-auto text-table"
          href={apiUrl("/audit/export.csv", { ...filters, from: resolveFrom(filters.from) })}
          download
        >
          Export CSV
        </a>
      </FilterBar>
      <div className="rounded border bg-surface">
        <DataTable
          label="Audit log"
          columns={COLUMNS}
          rows={data?.items}
          rowId={(e) => String(e.id)}
          selected={selected ? String(selected.id) : null}
          onOpen={(e) => {
            set({ entry: String(e.id), page });
          }}
          keys={{}}
          dimmed={isPlaceholderData}
          error={error}
          retry={() => void refetch()}
          skeleton={16}
          empty={<EmptyState title="Nothing recorded for these filters." />}
        />
        {data && data.total > 0 && (
          <Pagination
            noun="entries"
            page={Number(page)}
            pageSize={PAGE_SIZE}
            total={data.total}
            onChange={(next) => {
              set({ page: String(next), entry: "" });
            }}
          />
        )}
      </div>
      <p className="text-label text-ink-2">Entries cannot be changed or deleted, not even by an administrator.</p>
      {selected && (
        <Entry
          entry={selected}
          onClose={() => {
            set({ entry: "", page });
          }}
        />
      )}
    </div>
  );
}

function Entry({ entry, onClose }: { entry: AuditEntry; onClose: () => void }) {
  const mono = (text: string | null) => text && <span className="num break-all">{text}</span>;
  return (
    <Drawer open onClose={onClose} title={entry.action}>
      <KeyValue
        rows={[
          ["Entry", mono(String(entry.id))],
          ["Time", <Time key="t" at={entry.occurred_at} exact />],
          ["Who", entry.actor_username ?? <None>System</None>],
          ["Outcome", <Outcome key="o" value={entry.outcome} />],
          ["Target", entry.target_type && mono(`${entry.target_type} ${entry.target_id ?? ""}`)],
          ["From", mono(entry.source_ip)],
          ["User agent", mono(entry.user_agent)],
        ]}
      />
      <h3 className="mt-6 mb-2 text-table font-medium">Details</h3>
      {entry.details ? (
        <Payload>{JSON.stringify(entry.details, null, 2)}</Payload>
      ) : (
        <p className="text-table text-ink-2">No further details were recorded.</p>
      )}
    </Drawer>
  );
}
