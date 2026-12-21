import { useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { type FormEvent, useMemo, useState } from "react";

import { useTitle } from "@/app/title";
import { DataTable } from "@/design/DataTable";
import { Button, Field, FormError, Input, Select } from "@/design/controls";
import { cx } from "@/design/cx";
import { CopyButton, None, Time } from "@/design/data";
import { FilterBar } from "@/design/filters";
import { Confirm, Dialog, DialogActions } from "@/design/overlays";
import { EmptyState, Panel } from "@/design/states";
import { api, messageOf } from "@/lib/api";
import { kindLabel, number } from "@/lib/format";
import { useAction } from "@/lib/queries";
import type { Sensor, SensorKind } from "@/lib/types";

import { Snippets } from "./Snippets";

export default function SensorsPage() {
  useTitle("Sensors");
  const [adding, setAdding] = useState(false);
  const [created, setCreated] = useState<{ name: string; key: string } | null>(null);
  const [revoking, setRevoking] = useState<Sensor | null>(null);
  const { data, error, refetch } = useQuery({
    queryKey: ["sensors"],
    queryFn: () => api.get<Sensor[]>("/sensors"),
    refetchInterval: 15_000,
  });
  const revoke = useAction((id: string) => api.delete(`/sensors/${id}`), ["sensors"]);
  const columns = useMemo<ColumnDef<Sensor>[]>(
    () => [
      {
        id: "name",
        header: "Name",
        cell: ({ row }) => (
          <span className={cx("font-medium", !row.original.is_active && "text-ink-2")}>{row.original.name}</span>
        ),
      },
      {
        id: "kind",
        header: "Kind",
        cell: ({ row }) => kindLabel[row.original.kind],
        meta: { width: "120px" },
      },
      {
        id: "key",
        header: "Key starts with",
        cell: ({ row }) => <span className="num">{row.original.key_prefix}…</span>,
        meta: { width: "160px" },
      },
      {
        id: "rate",
        header: "Events/min",
        cell: ({ row }) => number(Math.round(row.original.events_per_minute)),
        meta: { width: "96px", align: "right" },
      },
      {
        id: "day",
        header: "Last 24 h",
        cell: ({ row }) => number(row.original.events_24h),
        meta: { width: "96px", align: "right" },
      },
      {
        id: "seen",
        header: "Last seen",
        cell: ({ row }) => (row.original.last_seen_at ? <Time at={row.original.last_seen_at} /> : <None>Never</None>),
        meta: { width: "120px" },
      },
      {
        id: "action",
        header: () => <span className="sr-only">Action</span>,
        cell: ({ row }) =>
          row.original.is_active ? (
            <button
              type="button"
              className="link"
              onClick={() => {
                setRevoking(row.original);
              }}
            >
              Revoke
            </button>
          ) : (
            <span className="text-ink-2">Revoked</span>
          ),
        meta: { width: "88px" },
      },
    ],
    [],
  );
  return (
    <div className="space-y-5">
      <FilterBar
        aside={
          <Button
            variant="primary"
            onClick={() => {
              setAdding(true);
            }}
          >
            Add a sensor
          </Button>
        }
      >
        <p className="text-table text-ink-2">A sensor sends events with its own key. Revoke the key to cut it off.</p>
      </FilterBar>
      <div className="rounded border bg-surface">
        <DataTable
          label="Sensors"
          columns={columns}
          rows={data}
          rowId={(s) => s.id}
          error={error}
          retry={() => void refetch()}
          skeleton={4}
          empty={
            <EmptyState title="No sensors yet.">Add one to get a key, then use a snippet below to send events.</EmptyState>
          }
        />
      </div>
      <Panel title="Connect an application">
        <Snippets />
      </Panel>
      {adding && (
        <NewSensor
          onClose={() => {
            setAdding(false);
          }}
          onCreated={(sensor) => {
            setAdding(false);
            setCreated(sensor);
          }}
        />
      )}
      {created && (
        <Dialog
          open
          title={`Key for ${created.name}`}
          onClose={() => {
            setCreated(null);
          }}
        >
          <p className="text-table text-ink-2">
            Copy it now. Only a hash is stored, so this is the one time it can be shown.
          </p>
          <p data-testid="api-key" className="num my-3 rounded border bg-bg p-3 text-table break-all select-all">
            {created.key}
          </p>
          <CopyButton text={created.key} label="Copy key" />
          <DialogActions>
            <Button
              variant="primary"
              onClick={() => {
                setCreated(null);
              }}
            >
              I have saved the key
            </Button>
          </DialogActions>
        </Dialog>
      )}
      {revoking && (
        <Confirm
          title={`Revoke the key of ${revoking.name}?`}
          action="Revoke key"
          onConfirm={() => revoke.mutateAsync(revoking.id)}
          onClose={() => {
            setRevoking(null);
          }}
        >
          Its events are refused from now on. This cannot be undone; a new sensor gets a new key.
        </Confirm>
      )}
    </div>
  );
}

function NewSensor({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (sensor: { name: string; key: string }) => void;
}) {
  const [name, setName] = useState("");
  const [kind, setKind] = useState<SensorKind>("app");
  const create = useAction(
    (body: { name: string; kind: SensorKind }) => api.post<Sensor & { api_key: string }>("/sensors", body),
    ["sensors"],
  );
  const submit = (e: FormEvent) => {
    e.preventDefault();
    create.mutate(
      { name: name.trim(), kind },
      {
        onSuccess: (sensor) => {
          onCreated({ name: sensor.name, key: sensor.api_key });
        },
      },
    );
  };
  return (
    <Dialog open onClose={onClose} title="Add a sensor">
      <form onSubmit={submit} className="space-y-3">
        <Field label="Name" hint="Where it runs, for example: customer portal">
          {(p) => (
            <Input
              {...p}
              autoFocus
              required
              maxLength={120}
              value={name}
              onChange={(e) => {
                setName(e.target.value);
              }}
            />
          )}
        </Field>
        <Field label="Kind">
          {(p) => (
            <Select
              {...p}
              className="w-full"
              value={kind}
              onChange={(e) => {
                setKind(e.target.value as SensorKind);
              }}
            >
              {(Object.keys(kindLabel) as SensorKind[]).map((k) => (
                <option key={k} value={k}>
                  {kindLabel[k]}
                </option>
              ))}
            </Select>
          )}
        </Field>
        {create.error && <FormError>{messageOf(create.error)}</FormError>}
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={!name.trim()} busy={create.isPending}>
            Create key
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
