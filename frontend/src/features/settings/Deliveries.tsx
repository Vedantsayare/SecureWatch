import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { Link } from "react-router-dom";

import { DataTable } from "@/design/DataTable";
import { Time } from "@/design/data";
import { Pagination } from "@/design/filters";
import { EmptyState, Panel } from "@/design/states";
import { api } from "@/lib/api";
import type { Delivery, Page } from "@/lib/types";

const PAGE_SIZE = 10;

const COLUMNS: ColumnDef<Delivery>[] = [
  {
    id: "sent",
    header: "Time",
    cell: ({ row }) => <Time at={row.original.sent_at} exact />,
    meta: { width: "184px" },
  },
  { id: "channel", header: "Channel", cell: ({ row }) => row.original.channel_name, meta: { width: "136px" } },
  {
    id: "alert",
    header: "Alert",
    cell: ({ row }) =>
      row.original.alert_id ? (
        <Link to={`/alerts/${row.original.alert_id}`} className="hover:underline">
          {row.original.alert_title}
        </Link>
      ) : (
        <span className="text-ink-2">Test or digest</span>
      ),
  },
  {
    id: "attempt",
    header: "Attempt",
    cell: ({ row }) => row.original.attempt,
    meta: { width: "72px", align: "right" },
  },
  {
    id: "status",
    header: "Result",
    cell: ({ row }) =>
      row.original.status === "sent" ? (
        "Sent"
      ) : (
        <span className="text-critical" title={row.original.error ?? undefined}>
          Failed: {row.original.error}
        </span>
      ),
    meta: { width: "22%" },
  },
];

export function Deliveries() {
  const [page, setPage] = useState(1);
  const { data, error, refetch } = useQuery({
    queryKey: ["deliveries", page],
    queryFn: () => api.get<Page<Delivery>>("/notifications/deliveries", { page, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
    refetchInterval: 20_000,
  });
  return (
    <Panel flush title="Delivery log">
      <DataTable
        label="Delivery log"
        columns={COLUMNS}
        rows={data?.items}
        rowId={(d) => String(d.id)}
        error={error}
        retry={() => void refetch()}
        skeleton={4}
        empty={<EmptyState title="Nothing has been sent yet." />}
      />
      {data && data.total > PAGE_SIZE && (
        <Pagination noun="deliveries" page={page} pageSize={PAGE_SIZE} total={data.total} onChange={setPage} />
      )}
    </Panel>
  );
}
