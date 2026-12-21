import { useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { useTitle } from "@/app/title";
import { DataTable } from "@/design/DataTable";
import { SeverityBadge } from "@/design/badges";
import { Toggle } from "@/design/controls";
import { None, Time } from "@/design/data";
import { EmptyState } from "@/design/states";
import { useToast } from "@/design/toast";
import { api, messageOf } from "@/lib/api";
import { number } from "@/lib/format";
import { useAction } from "@/lib/queries";
import type { Rule } from "@/lib/types";

import { RuleDrawer } from "./RuleDrawer";

export default function RulesPage() {
  useTitle("Detection rules");
  const [params, setParams] = useSearchParams();
  const selected = params.get("rule");
  const { data, error, refetch } = useQuery({ queryKey: ["rules"], queryFn: () => api.get<Rule[]>("/rules") });
  const rule = data?.find((r) => r.key === selected);
  const columns = useMemo<ColumnDef<Rule>[]>(
    () => [
      {
        id: "title",
        header: "Rule",
        cell: ({ row }) => (
          <span title={row.original.description}>
            <span className="font-medium">{row.original.title}</span>
            <span className="text-ink-2"> · {row.original.description}</span>
          </span>
        ),
      },
      {
        id: "severity",
        header: "Severity",
        cell: ({ row }) => <SeverityBadge severity={row.original.severity_default} />,
        meta: { width: "104px" },
      },
      {
        id: "technique",
        header: "Technique",
        cell: ({ row }) => <span className="num">{row.original.mitre_technique ?? "–"}</span>,
        meta: { width: "100px", from: "lg" },
      },
      {
        id: "count",
        header: "Alerts, 7 d",
        cell: ({ row }) => (
          <Link to={`/alerts?rule_key=${row.original.key}&status=`} className="hover:underline">
            {number(row.original.alerts_7d)}
          </Link>
        ),
        meta: { width: "92px", align: "right" },
      },
      {
        id: "last",
        header: "Last raised",
        cell: ({ row }) =>
          row.original.last_triggered ? <Time at={row.original.last_triggered} /> : <None>Never</None>,
        meta: { width: "112px" },
      },
      {
        id: "enabled",
        header: "Active",
        cell: ({ row }) => <RuleToggle rule={row.original} />,
        meta: { width: "92px" },
      },
    ],
    [],
  );
  return (
    <div className="space-y-3">
      <p className="text-table text-ink-2">
        Every incoming event is checked against these rules. Open one to change its thresholds and to try them on past
        events first.
      </p>
      <div className="rounded border bg-surface">
        <DataTable
          label="Detection rules"
          columns={columns}
          rows={data}
          rowId={(r) => r.key}
          selected={selected}
          onOpen={(r) => {
            setParams({ rule: r.key });
          }}
          error={error}
          retry={() => void refetch()}
          empty={<EmptyState title="No rules are installed." />}
        />
      </div>
      {rule && (
        <RuleDrawer
          key={rule.key}
          rule={rule}
          onClose={() => {
            setParams({});
          }}
        />
      )}
    </div>
  );
}

function RuleToggle({ rule }: { rule: Rule }) {
  const toast = useToast();
  const toggle = useAction((enabled: boolean) => api.patch(`/rules/${rule.id}`, { enabled }), ["rules"]);
  return (
    <Toggle
      on={rule.enabled}
      label={`${rule.title} active`}
      disabled={toggle.isPending}
      onChange={(enabled) => {
        toggle.mutate(enabled, {
          onSuccess: () => {
            toast({ text: `${rule.title} is ${enabled ? "on" : "off"}.` });
          },
          onError: (e) => {
            toast({ text: messageOf(e) });
          },
        });
      }}
    />
  );
}
