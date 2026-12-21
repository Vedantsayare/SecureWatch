import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { useMe } from "@/app/auth";
import { SeverityBadge, StatusBadge } from "@/design/badges";
import { Button, Field, FormError, Select, Textarea } from "@/design/controls";
import { CopyButton, Ip, KeyValue, Payload, Time } from "@/design/data";
import { Confirm, Drawer } from "@/design/overlays";
import { ErrorState, SkeletonRows } from "@/design/states";
import { useToast } from "@/design/toast";
import { api, messageOf } from "@/lib/api";
import { severityLabel, triageLabel, typeLabel } from "@/lib/format";
import { useAction, useEvent } from "@/lib/queries";
import { type EventDetail, SEVERITIES, type Severity, type TriageStatus } from "@/lib/types";

import { DrawerSection } from "../alerts/AlertDrawer";

export function EventDrawer({ id, onClose }: { id: string; onClose: () => void }) {
  const { data: event, error, refetch } = useEvent(id);
  return (
    <Drawer
      open
      onClose={onClose}
      title={event ? typeLabel[event.event_type] : `Event ${id}`}
      header={
        event && (
          <div className="mb-1 flex items-center gap-3">
            <SeverityBadge severity={event.severity} tint />
            <span className="num text-label text-ink-2">#{event.id}</span>
          </div>
        )
      }
    >
      {event ? (
        <Detail key={event.updated_at} event={event} onDeleted={onClose} />
      ) : error ? (
        <ErrorState error={error} retry={() => void refetch()} />
      ) : (
        <SkeletonRows rows={8} />
      )}
    </Drawer>
  );
}

function Detail({ event, onDeleted }: { event: EventDetail; onDeleted: () => void }) {
  const raw = event.raw ? JSON.stringify(event.raw, null, 2) : "";
  const mono = (text: string | null) => text && <span className="num break-all">{text}</span>;
  return (
    <>
      <p className="break-words">{event.description}</p>
      <KeyValue
        className="mt-4"
        rows={[
          ["Time", <Time key="t" at={event.occurred_at} exact />],
          ["Received", <Time key="r" at={event.received_at} exact />],
          [
            "Source IP",
            <span key="ip" className="flex items-center gap-3">
              <Ip ip={event.source_ip} />
              {event.country_code && <span className="text-ink-2">{event.country_code}</span>}
            </span>,
          ],
          ["User", event.username],
          [
            "Request",
            event.endpoint && mono([event.http_method, event.endpoint, event.status_code].filter(Boolean).join(" ")),
          ],
          ["User agent", mono(event.user_agent)],
          ["Sensor", event.sensor_name],
        ]}
      />
      {event.alerts.length > 0 && (
        <DrawerSection title="Part of these alerts">
          <ul>
            {event.alerts.map((a) => (
              <li key={a.id} className="flex h-8 items-center gap-3 text-table">
                <SeverityBadge severity={a.severity} />
                <Link to={`/alerts/${a.id}`} className="min-w-0 flex-1 truncate hover:underline">
                  {a.title}
                </Link>
                <StatusBadge status={a.status} />
              </li>
            ))}
          </ul>
        </DrawerSection>
      )}
      <DrawerSection title="Raw payload" aside={raw && <CopyButton text={raw} />}>
        {raw ? <Payload>{raw}</Payload> : <p className="text-table text-ink-2">The sensor sent nothing beyond these fields.</p>}
      </DrawerSection>
      <DrawerSection title="Triage">
        <TriageForm event={event} />
      </DrawerSection>
      <DeleteEvent id={event.id} onDeleted={onDeleted} />
    </>
  );
}

function TriageForm({ event }: { event: EventDetail }) {
  const [severity, setSeverity] = useState(event.severity);
  const [triage, setTriage] = useState(event.triage_status);
  const [notes, setNotes] = useState(event.analyst_notes ?? "");
  const toast = useToast();
  const save = useAction(
    (patch: object) => api.patch<EventDetail>(`/events/${String(event.id)}`, patch),
    ["event", "events", "dashboard"],
  );
  const patch = {
    ...(severity !== event.severity && { severity }),
    ...(triage !== event.triage_status && { triage_status: triage }),
    ...(notes !== (event.analyst_notes ?? "") && { analyst_notes: notes }),
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate(patch, {
      onSuccess: () => {
        toast({ text: "The event is updated." });
      },
    });
  };
  return (
    <form onSubmit={submit} className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <Field label="Severity">
          {(p) => (
            <Select
              {...p}
              className="w-full"
              value={severity}
              onChange={(e) => {
                setSeverity(e.target.value as Severity);
              }}
            >
              {SEVERITIES.map((s) => (
                <option key={s} value={s}>
                  {severityLabel[s]}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field label="Status">
          {(p) => (
            <Select
              {...p}
              className="w-full"
              value={triage}
              onChange={(e) => {
                setTriage(e.target.value as TriageStatus);
              }}
            >
              {(Object.keys(triageLabel) as TriageStatus[]).map((t) => (
                <option key={t} value={t}>
                  {triageLabel[t]}
                </option>
              ))}
            </Select>
          )}
        </Field>
      </div>
      <Field label="Notes">
        {(p) => (
          <Textarea
            {...p}
            maxLength={4000}
            value={notes}
            onChange={(e) => {
              setNotes(e.target.value);
            }}
          />
        )}
      </Field>
      {save.error && <FormError>{messageOf(save.error)}</FormError>}
      <Button type="submit" variant="primary" disabled={Object.keys(patch).length === 0} busy={save.isPending}>
        Save changes
      </Button>
    </form>
  );
}

function DeleteEvent({ id, onDeleted }: { id: number; onDeleted: () => void }) {
  const me = useMe();
  const [asking, setAsking] = useState(false);
  const remove = useAction(() => api.delete(`/events/${String(id)}`), ["events", "dashboard"]);
  if (me.role !== "admin") return null;
  return (
    <div className="mt-8 border-t pt-4">
      <Button
        variant="danger"
        size="sm"
        onClick={() => {
          setAsking(true);
        }}
      >
        Delete event
      </Button>
      {asking && (
        <Confirm
          title="Delete this event?"
          action="Delete event"
          onConfirm={async () => {
            await remove.mutateAsync(undefined);
            onDeleted();
          }}
          onClose={() => {
            setAsking(false);
          }}
        >
          It disappears from searches, charts and the evidence of its alerts. The audit log keeps a record of the
          deletion.
        </Confirm>
      )}
    </div>
  );
}
