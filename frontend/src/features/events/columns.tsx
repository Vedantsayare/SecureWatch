import type { ColumnDef } from "@tanstack/react-table";
import { Link } from "react-router-dom";

import { SeverityBadge } from "@/design/badges";
import { Ip, None, Time } from "@/design/data";
import { clock, triageLabel, typeLabel } from "@/lib/format";
import type { EventRow } from "@/lib/types";

type Column = ColumnDef<EventRow>;

export const severityColumn: Column = {
  id: "severity",
  header: "Severity",
  cell: ({ row }) => <SeverityBadge severity={row.original.severity} />,
  meta: { width: "104px", sort: "severity" },
};
export const timeColumn: Column = {
  id: "time",
  header: "Time",
  cell: ({ row }) => <Time at={row.original.occurred_at} />,
  meta: { width: "104px", sort: "occurred_at" },
};
export const exactTimeColumn: Column = {
  id: "exact",
  header: "Time",
  cell: ({ row }) => <Time at={row.original.occurred_at} exact />,
  meta: { width: "168px", sort: "occurred_at" },
};
export const clockColumn: Column = {
  id: "clock",
  header: "Time",
  cell: ({ row }) => (
    <time className="num" dateTime={row.original.occurred_at} title={row.original.occurred_at}>
      {clock(row.original.occurred_at)}
    </time>
  ),
  meta: { width: "84px" },
};
export const typeColumn: Column = {
  id: "type",
  header: "Type",
  cell: ({ row }) => typeLabel[row.original.event_type],
  meta: { width: "128px", sort: "event_type" },
};
export const ipColumn: Column = {
  id: "ip",
  header: "Source IP",
  cell: ({ row }) => <Ip ip={row.original.source_ip} />,
  meta: { width: "152px", sort: "source_ip" },
};
/** The text comes from the sender of the event. React writes it as text, never as markup. */
export const descriptionColumn: Column = {
  id: "description",
  header: "Description",
  cell: ({ row }) => (
    <Link to={`/events/${String(row.original.id)}`} title={row.original.description} className="hover:underline">
      {row.original.description}
    </Link>
  ),
};
export const plainDescriptionColumn: Column = {
  ...descriptionColumn,
  cell: ({ row }) => <span title={row.original.description}>{row.original.description}</span>,
};
export const userColumn: Column = {
  id: "username",
  header: "User",
  cell: ({ row }) => row.original.username ?? <None>–</None>,
  meta: { width: "120px", sort: "username", from: "lg" },
};
export const endpointColumn: Column = {
  id: "endpoint",
  header: "Endpoint",
  cell: ({ row }) =>
    row.original.endpoint ? (
      <span className="num text-label" title={row.original.endpoint}>
        {row.original.endpoint}
      </span>
    ) : (
      <None>–</None>
    ),
  meta: { width: "168px", from: "xl" },
};
export const triageColumn: Column = {
  id: "triage",
  header: "Triage",
  cell: ({ row }) => <span className="text-label text-ink-2">{triageLabel[row.original.triage_status]}</span>,
  meta: { width: "92px", from: "lg" },
};
