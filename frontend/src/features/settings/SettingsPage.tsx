import { useQuery } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { useTitle } from "@/app/title";
import { Button, Checkbox, Field, FormError, Input } from "@/design/controls";
import { CopyButton, KeyValue } from "@/design/data";
import { ErrorState, Panel, SkeletonRows } from "@/design/states";
import { useToast } from "@/design/toast";
import { api, messageOf } from "@/lib/api";
import { useAction } from "@/lib/queries";
import type { AppSettings } from "@/lib/types";

import { Channels } from "./Channels";
import { Deliveries } from "./Deliveries";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export default function SettingsPage() {
  useTitle("Settings");
  const { data, error, refetch } = useQuery({
    queryKey: ["settings"],
    queryFn: () => api.get<AppSettings>("/settings"),
  });
  return (
    <div className="mx-auto max-w-[1360px] space-y-5">
      <Channels mail={data?.mail_configured ?? true} />
      <Deliveries />
      {error && !data ? (
        <ErrorState error={error} retry={() => void refetch()} />
      ) : !data ? (
        <SkeletonRows rows={5} />
      ) : (
        <div className="grid grid-cols-2 items-start gap-5 max-lg:grid-cols-1">
          <Hours key={JSON.stringify(data.business_hours)} settings={data} />
          <div className="space-y-5">
            <Retention key={data.retention_days} settings={data} />
            <Blocklist settings={data} />
          </div>
        </div>
      )}
    </div>
  );
}

function useSave() {
  const toast = useToast();
  const save = useAction((patch: object) => api.patch<AppSettings>("/settings", patch), ["settings"]);
  return {
    ...save,
    submit: (patch: object) => (e: FormEvent) => {
      e.preventDefault();
      save.mutate(patch, {
        onSuccess: () => {
          toast({ text: "Settings saved." });
        },
      });
    },
  };
}

function Hours({ settings }: { settings: AppSettings }) {
  const [hours, setHours] = useState(settings.business_hours);
  const save = useSave();
  return (
    <Panel title="Business hours">
      <form onSubmit={save.submit({ business_hours: hours })} className="space-y-4">
        <p className="text-table text-ink-2">
          Used by the off-hours rule: access to the admin area outside these times raises an alert.
        </p>
        <div className="grid grid-cols-[1fr_1fr_2fr] gap-3">
          <Field label="From">
            {(p) => (
              <Input
                {...p}
                type="time"
                required
                value={hours.start}
                onChange={(e) => {
                  setHours((h) => ({ ...h, start: e.target.value }));
                }}
              />
            )}
          </Field>
          <Field label="To">
            {(p) => (
              <Input
                {...p}
                type="time"
                required
                value={hours.end}
                onChange={(e) => {
                  setHours((h) => ({ ...h, end: e.target.value }));
                }}
              />
            )}
          </Field>
          <Field label="Time zone">
            {(p) => (
              <Input
                {...p}
                list="zones"
                required
                value={hours.timezone}
                onChange={(e) => {
                  setHours((h) => ({ ...h, timezone: e.target.value }));
                }}
              />
            )}
          </Field>
          <datalist id="zones">
            {Intl.supportedValuesOf("timeZone").map((z) => (
              <option key={z} value={z} />
            ))}
          </datalist>
        </div>
        <fieldset>
          <legend className="mb-1 text-label text-ink-2">Working days</legend>
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            {DAYS.map((name, i) => (
              <Checkbox
                key={name}
                label={name}
                checked={hours.days.includes(i + 1)}
                onChange={(e) => {
                  setHours((h) => ({
                    ...h,
                    days: e.target.checked ? [...h.days, i + 1].sort() : h.days.filter((d) => d !== i + 1),
                  }));
                }}
              />
            ))}
          </div>
        </fieldset>
        {save.error && <FormError>{messageOf(save.error)}</FormError>}
        <Button type="submit" variant="primary" disabled={hours.days.length === 0} busy={save.isPending}>
          Save hours
        </Button>
      </form>
    </Panel>
  );
}

function Retention({ settings }: { settings: AppSettings }) {
  const [days, setDays] = useState(String(settings.retention_days));
  const save = useSave();
  const value = Number(days);
  const valid = Number.isInteger(value) && value >= 7 && value <= 730;
  return (
    <Panel title="Retention">
      <form onSubmit={save.submit({ retention_days: value })} className="space-y-3">
        <Field
          label="Keep events for"
          hint="Alerts, incidents and the audit log are kept longer than their events."
          error={valid ? undefined : "Enter 7 to 730 days."}
        >
          {(p) => (
            <span className="flex items-center gap-2">
              <Input
                {...p}
                inputMode="numeric"
                className="num max-w-24 text-right"
                value={days}
                onChange={(e) => {
                  setDays(e.target.value);
                }}
              />
              <span className="text-table text-ink-2">days</span>
            </span>
          )}
        </Field>
        {save.error && <FormError>{messageOf(save.error)}</FormError>}
        <Button type="submit" disabled={!valid || value === settings.retention_days} busy={save.isPending}>
          Save retention
        </Button>
      </form>
    </Panel>
  );
}

function Blocklist({ settings }: { settings: AppSettings }) {
  return (
    <Panel title="Blocklist feed">
      <p className="mb-3 text-table text-ink-2">
        A plain list of addresses marked for blocking, one per line, for a firewall to fetch.
      </p>
      <KeyValue
        rows={[
          [
            "Address",
            <span key="u" className="flex flex-wrap items-baseline gap-x-3">
              <span className="num break-all">{settings.blocklist_url}</span>
              <CopyButton text={settings.blocklist_url} />
            </span>,
          ],
          [
            "Token",
            settings.blocklist_configured
              ? "Set on the server as BLOCKLIST_TOKEN. Send it as a Bearer token."
              : "Not set, so the feed is off. Set BLOCKLIST_TOKEN on the server.",
          ],
        ]}
      />
    </Panel>
  );
}
