import { type FormEvent, useState } from "react";

import { Button, Checkbox, Field, FormError, Select } from "@/design/controls";
import { Dialog, DialogActions } from "@/design/overlays";
import { api, messageOf } from "@/lib/api";
import { ruleLabel, severityLabel } from "@/lib/format";
import { useAction } from "@/lib/queries";
import { type Channel, SEVERITIES, type Severity } from "@/lib/types";

export function RouteDialog({ channel, onClose }: { channel: Channel; onClose: () => void }) {
  const [severity, setSeverity] = useState<Severity>("high");
  const [rules, setRules] = useState<string[]>([]);
  const save = useAction(
    () =>
      api.post("/notifications/rules", {
        channel_id: channel.id,
        min_severity: severity,
        rule_keys: rules.length ? rules : null,
      }),
    ["routes"],
  );
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate(undefined, { onSuccess: onClose });
  };
  return (
    <Dialog open onClose={onClose} title={`What ${channel.name} receives`}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Lowest severity">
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
                  {s === "critical" ? "Critical only" : `${severityLabel[s]} and above`}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <fieldset>
          <legend className="mb-1 text-label text-ink-2">Rules (none ticked means all)</legend>
          <div className="grid grid-cols-2 gap-1">
            {Object.entries(ruleLabel).map(([key, label]) => (
              <Checkbox
                key={key}
                label={label}
                checked={rules.includes(key)}
                onChange={(e) => {
                  setRules((list) => (e.target.checked ? [...list, key] : list.filter((k) => k !== key)));
                }}
              />
            ))}
          </div>
        </fieldset>
        {save.error && <FormError>{messageOf(save.error)}</FormError>}
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={save.isPending}>
            Add route
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
