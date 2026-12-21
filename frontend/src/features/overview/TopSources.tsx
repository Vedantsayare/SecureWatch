import type { ColumnDef } from "@tanstack/react-table";
import { Link, useNavigate } from "react-router-dom";

import { DataTable } from "@/design/DataTable";
import { RiskBar } from "@/design/badges";
import { Ip, None, Time } from "@/design/data";
import { EmptyState, Panel } from "@/design/states";
import { useTopSources } from "@/lib/queries";
import type { IpRow } from "@/lib/types";

export const riskColumns: ColumnDef<IpRow>[] = [
  { id: "ip", header: "Address", cell: ({ row }) => <Ip ip={row.original.ip} />, meta: { width: "150px" } },
  {
    id: "risk",
    header: "Risk",
    cell: ({ row }) => <RiskBar score={row.original.risk_score} />,
  },
  {
    id: "country",
    header: "Country",
    cell: ({ row }) => row.original.country_code ?? <None>–</None>,
    meta: { width: "72px" },
  },
  {
    id: "seen",
    header: "Last seen",
    cell: ({ row }) =>
      row.original.last_seen ? <Time at={row.original.last_seen} className="text-ink-2" /> : <None>never</None>,
    meta: { width: "104px" },
  },
];

export function TopSources() {
  const navigate = useNavigate();
  const { data, error, refetch } = useTopSources();
  return (
    <Panel
      flush
      title="Top sources"
      aside={
        <Link className="link" to="/ips">
          All addresses
        </Link>
      }
    >
      <DataTable
        label="Addresses with the highest risk"
        columns={riskColumns}
        rows={data}
        rowId={(r) => r.ip}
        onOpen={(r) => navigate(`/ips/${encodeURIComponent(r.ip)}`)}
        error={error}
        retry={() => void refetch()}
        skeleton={5}
        empty={<EmptyState title="No addresses seen yet." />}
      />
    </Panel>
  );
}
