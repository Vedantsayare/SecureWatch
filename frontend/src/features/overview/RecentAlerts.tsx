import type { ColumnDef } from "@tanstack/react-table";
import { Link, useNavigate } from "react-router-dom";

import { DataTable } from "@/design/DataTable";
import { SeverityBadge, StatusBadge } from "@/design/badges";
import { Time } from "@/design/data";
import { EmptyState, Panel } from "@/design/states";
import { useActivity } from "@/lib/queries";
import type { Alert } from "@/lib/types";

const COLUMNS: ColumnDef<Alert>[] = [
  {
    id: "severity",
    header: "Severity",
    cell: ({ row }) => <SeverityBadge severity={row.original.severity} />,
    meta: { width: "104px" },
  },
  {
    id: "title",
    header: "Alert",
    cell: ({ row }) => (
      <Link to={`/alerts/${row.original.id}`} title={row.original.title} className="hover:underline">
        {row.original.title}
      </Link>
    ),
  },
  {
    id: "status",
    header: "Status",
    cell: ({ row }) => <StatusBadge status={row.original.status} />,
    meta: { width: "116px" },
  },
  {
    id: "seen",
    header: "Last seen",
    cell: ({ row }) => <Time at={row.original.last_seen} className="text-ink-2" />,
    meta: { width: "104px" },
  },
];

export function RecentAlerts() {
  const navigate = useNavigate();
  const { data, error, refetch } = useActivity();
  return (
    <Panel
      flush
      title="Recent alerts"
      aside={
        <Link className="link" to="/alerts">
          All alerts
        </Link>
      }
    >
      <DataTable
        label="Recent alerts"
        columns={COLUMNS}
        rows={data?.alerts}
        rowId={(a) => a.id}
        severity={(a) => a.severity}
        onOpen={(a) => navigate(`/alerts/${a.id}`)}
        error={error}
        retry={() => void refetch()}
        skeleton={8}
        empty={<EmptyState title="No alerts so far.">Detection is running and has found nothing to report.</EmptyState>}
      />
    </Panel>
  );
}
