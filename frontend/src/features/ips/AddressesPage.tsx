import type { ColumnDef } from "@tanstack/react-table";
import { useQuery } from "@tanstack/react-query";
import { useCallback, useState } from "react";
import { useNavigate } from "react-router-dom";

import { useTitle } from "@/app/title";
import { DataTable } from "@/design/DataTable";
import { Button } from "@/design/controls";
import { Time } from "@/design/data";
import { FilterBar, SearchInput, Segmented } from "@/design/filters";
import { EmptyState } from "@/design/states";
import { api } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { number } from "@/lib/format";
import type { IpRow } from "@/lib/types";

import { riskColumns } from "../overview/TopSources";
import { WatchDialog } from "./WatchDialog";

const FILTERS = { q: "", show: "risk" };
const LIMIT = 50;

const COLUMNS: ColumnDef<IpRow>[] = [
  ...riskColumns.slice(0, 3),
  {
    id: "events",
    header: "Events",
    cell: ({ row }) => number(row.original.event_count),
    meta: { width: "84px", align: "right" },
  },
  {
    id: "alerts",
    header: "Alerts",
    cell: ({ row }) => number(row.original.alert_count),
    meta: { width: "72px", align: "right" },
  },
  {
    id: "watch",
    header: "Watchlist",
    cell: ({ row }) =>
      row.original.watchlisted ? (
        <span title={row.original.watch_reason ?? undefined}>
          {row.original.blocked ? "Watched, blocked" : "Watched"}
          <span className="text-ink-2"> · {row.original.watch_reason}</span>
        </span>
      ) : null,
    meta: { width: "34%" },
  },
  {
    id: "until",
    header: "Watch ends",
    cell: ({ row }) =>
      row.original.watchlisted ? (
        row.original.watch_expires_at ? (
          <Time at={row.original.watch_expires_at} />
        ) : (
          "No end date"
        )
      ) : null,
    meta: { width: "96px", from: "lg" },
  },
  ...riskColumns.slice(3),
];

/** Every known address by risk, and the watchlist. */
export default function AddressesPage() {
  useTitle("Addresses");
  const navigate = useNavigate();
  const [adding, setAdding] = useState(false);
  const { values, set } = useFilters(FILTERS);
  const watched = values.show === "watchlist";
  const { data, error, refetch } = useQuery({
    queryKey: ["ips", values],
    queryFn: () =>
      watched ? api.get<IpRow[]>("/watchlist") : api.get<IpRow[]>("/ips", { q: values.q, limit: LIMIT }),
  });
  const rows = watched ? data?.filter((r) => r.ip.startsWith(values.q)) : data;
  const onSearch = useCallback(
    (q: string) => {
      set({ q: q.trim() });
    },
    [set],
  );
  return (
    <div className="space-y-4">
      <FilterBar
        aside={
          <Button
            onClick={() => {
              setAdding(true);
            }}
          >
            Watch an address
          </Button>
        }
      >
        <Segmented
          label="Show"
          value={values.show}
          onChange={(show) => {
            set({ show });
          }}
          options={[
            { value: "risk", label: "Highest risk" },
            { value: "watchlist", label: "Watchlist" },
          ]}
        />
        <SearchInput
          mono
          hotkey
          label="Find an address"
          placeholder="Starts with"
          className="w-48"
          value={values.q}
          onChange={onSearch}
        />
      </FilterBar>
      <div className="rounded border bg-surface">
        <DataTable
          label="Addresses"
          columns={COLUMNS}
          rows={rows}
          rowId={(r) => r.ip}
          onOpen={(r) => navigate(`/ips/${encodeURIComponent(r.ip)}`)}
          keys={{}}
          error={error}
          retry={() => void refetch()}
          empty={
            <EmptyState title={watched ? "Nothing is being watched." : "No address matches."}>
              {watched && "Add an address, and any event from it raises an alert."}
            </EmptyState>
          }
        />
        {!watched && data?.length === LIMIT && (
          <p className="border-t px-4 py-2.5 text-label text-ink-2">
            The {LIMIT} riskiest are shown. Type the start of an address to find others.
          </p>
        )}
      </div>
      {adding && (
        <WatchDialog
          onClose={() => {
            setAdding(false);
          }}
        />
      )}
    </div>
  );
}
