import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { SeverityBadge } from "@/design/badges";
import { Button, Field, FormError, Input, Select, Textarea } from "@/design/controls";
import { KeyValue, None, Time } from "@/design/data";
import { Drawer } from "@/design/overlays";
import { useToast } from "@/design/toast";
import { api, messageOf } from "@/lib/api";
import { number, plural, stageLabel } from "@/lib/format";
import { useAction } from "@/lib/queries";
import type { Backtest, Rule, RuleField } from "@/lib/types";

import { DrawerSection } from "../alerts/AlertDrawer";

type Values = Record<string, string>;

const UNIT: Record<RuleField["kind"], string> = { count: "", minutes: "minutes", days: "days", number: "", paths: "" };

function toText(value: number | string[] | undefined): string {
  return Array.isArray(value) ? value.join("\n") : String(value ?? "");
}

function parse(field: RuleField, text: string): number | string[] {
  if (field.kind !== "paths") return Number(text);
  return text
    .split("\n")
    .map((p) => p.trim())
    .filter(Boolean);
}

export function fieldError(field: RuleField, text: string): string {
  if (field.kind === "paths") return parse(field, text).toString() ? "" : "Enter at least one path.";
  const value = Number(text);
  if (!text.trim() || Number.isNaN(value)) return "Enter a number.";
  if (field.kind !== "number" && !Number.isInteger(value)) return "Enter a whole number.";
  if (value < field.minimum || value > field.maximum) {
    return `Enter a value from ${number(field.minimum)} to ${number(field.maximum)}.`;
  }
  return "";
}

export function RuleDrawer({ rule, onClose }: { rule: Rule; onClose: () => void }) {
  const saved: Values = Object.fromEntries(rule.fields.map((f) => [f.name, toText(rule.params[f.name])]));
  const defaults: Values = Object.fromEntries(rule.fields.map((f) => [f.name, toText(f.default)]));
  const [values, setValues] = useState(saved);
  const [days, setDays] = useState("7");
  const toast = useToast();
  const save = useAction((params: object) => api.patch(`/rules/${rule.id}`, { params }), ["rules"]);
  const test = useMutation({
    mutationFn: (body: object) => api.post<Backtest>(`/rules/${rule.id}/backtest`, body),
  });
  const errors = Object.fromEntries(rule.fields.map((f) => [f.name, fieldError(f, values[f.name] ?? "")]));
  const valid = Object.values(errors).every((e) => !e);
  const same = (a: Values, b: Values) => rule.fields.every((f) => a[f.name]?.trim() === b[f.name]?.trim());
  const params = () => Object.fromEntries(rule.fields.map((f) => [f.name, parse(f, values[f.name] ?? "")]));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate(params(), {
      onSuccess: () => {
        toast({ text: "Saved. New events are checked with these settings." });
      },
    });
  };
  return (
    <Drawer open onClose={onClose} title={rule.title}>
      <p>{rule.description}</p>
      <KeyValue
        className="mt-4"
        rows={[
          ["Severity", <SeverityBadge key="s" severity={rule.severity_default} />],
          ["Attack stage", stageLabel[rule.kill_chain_stage]],
          ["MITRE ATT&CK", rule.mitre_technique ? <span className="num">{rule.mitre_technique}</span> : <None />],
          [
            "Last change",
            <span key="c">
              <Time at={rule.updated_at} />
              {rule.updated_by && ` by ${rule.updated_by}`}
            </span>,
          ],
        ]}
      />
      <DrawerSection title="Thresholds">
        {rule.fields.length === 0 && <p className="text-table text-ink-2">This rule has nothing to adjust.</p>}
        <form onSubmit={submit} className="space-y-3">
          {rule.fields.map((f) => (
            <Field key={f.name} label={f.label} hint={f.help} error={errors[f.name]}>
              {(p) =>
                f.kind === "paths" ? (
                  <Textarea
                    {...p}
                    className="num"
                    value={values[f.name]}
                    onChange={(e) => {
                      setValues((v) => ({ ...v, [f.name]: e.target.value }));
                    }}
                  />
                ) : (
                  <span className="flex items-center gap-2">
                    <Input
                      {...p}
                      inputMode="decimal"
                      className="num max-w-28 text-right"
                      value={values[f.name]}
                      onChange={(e) => {
                        setValues((v) => ({ ...v, [f.name]: e.target.value }));
                      }}
                    />
                    <span className="text-table text-ink-2">{UNIT[f.kind]}</span>
                  </span>
                )
              }
            </Field>
          ))}
          {save.error && <FormError>{messageOf(save.error)}</FormError>}
          {rule.fields.length > 0 && (
            <div className="flex gap-2 pt-1">
              <Button type="submit" variant="primary" disabled={!valid || same(values, saved)} busy={save.isPending}>
                Save thresholds
              </Button>
              <Button
                variant="quiet"
                disabled={same(values, defaults)}
                onClick={() => {
                  setValues(defaults);
                }}
              >
                Use the defaults
              </Button>
            </div>
          )}
        </form>
      </DrawerSection>
      <DrawerSection title="Backtest">
        <p className="mb-3 text-table text-ink-2">
          Runs the values above against stored events. Nothing is saved and no alert is raised.
        </p>
        <div className="flex items-center gap-2">
          <Select
            aria-label="Days to test"
            value={days}
            onChange={(e) => {
              setDays(e.target.value);
            }}
          >
            <option value="1">Last day</option>
            <option value="7">Last 7 days</option>
            <option value="14">Last 14 days</option>
            <option value="30">Last 30 days</option>
          </Select>
          <Button
            disabled={!valid}
            busy={test.isPending}
            onClick={() => {
              test.mutate({ params: params(), days: Number(days) });
            }}
          >
            {test.isPending ? "Running" : "Run backtest"}
          </Button>
        </div>
        <div aria-live="polite" className="mt-4">
          {test.error && <FormError>{messageOf(test.error)}</FormError>}
          {test.data && <BacktestResult result={test.data} actual={rule.alerts_7d} />}
        </div>
      </DrawerSection>
    </Drawer>
  );
}

function BacktestResult({ result, actual }: { result: Backtest; actual: number }) {
  return (
    <>
      <p>
        This setting would have raised{" "}
        <strong className="font-medium">{plural(result.total, "alert")}</strong> over the last{" "}
        {plural(result.days, "day")}.
      </p>
      <p className="mt-0.5 text-label text-ink-2">
        {plural(result.events_checked, "event")} checked
        {result.truncated && ", the most recent ones only"}
        {result.days === 7 && `. The live rule raised ${number(actual)} in that time`}.
      </p>
      <ul className="mt-3 divide-y divide-line border-t">
        {result.alerts.map((a, i) => (
          <li key={i} className="py-2 text-table">
            <div className="flex items-baseline gap-3">
              <SeverityBadge severity={a.severity} />
              <span className="min-w-0 flex-1 truncate" title={a.description}>
                {a.title}
              </span>
              <Time at={a.first_seen} className="text-label text-ink-2" />
            </div>
          </li>
        ))}
      </ul>
      {result.total > result.alerts.length && (
        <p className="mt-2 text-label text-ink-2">
          The first {number(result.alerts.length)} of {number(result.total)} are listed.
        </p>
      )}
    </>
  );
}
