import { type FormEvent, useState } from "react";

import { Button, Checkbox, Field, FormError, Input, Select, Textarea } from "@/design/controls";
import { Dialog, DialogActions } from "@/design/overlays";
import { useToast } from "@/design/toast";
import { api, messageOf } from "@/lib/api";
import { useAction } from "@/lib/queries";
import type { IpRow } from "@/lib/types";

const DAY = 86_400_000;

export function WatchDialog({ ip, current, onClose }: { ip?: string; current?: IpRow; onClose: () => void }) {
  const [address, setAddress] = useState(ip ?? "");
  const [reason, setReason] = useState(current?.watch_reason ?? "");
  const [days, setDays] = useState(current?.watch_expires_at ? "keep" : "30");
  const [blocked, setBlocked] = useState(current?.blocked ?? false);
  const toast = useToast();
  const watch = useAction((body: object) => api.post("/watchlist", body), ["ip", "ips", "alert", "watchlist", "dashboard"]);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const expires =
      days === "keep"
        ? current?.watch_expires_at
        : days
          ? new Date(Date.now() + Number(days) * DAY).toISOString()
          : null;
    watch.mutate(
      { ip: address.trim(), reason: reason.trim(), expires_at: expires, blocked },
      {
        onSuccess: () => {
          toast({ text: blocked ? "Watched, and added to the blocklist feed." : "The address is now watched." });
          onClose();
        },
      },
    );
  };
  return (
    <Dialog open onClose={onClose} title={current?.watchlisted ? "Change the watchlist entry" : "Watch an address"}>
      <form onSubmit={submit} className="space-y-3">
        <p className="text-table text-ink-2">Any event from a watched address raises an alert.</p>
        <Field label="IP address">
          {(p) => (
            <Input
              {...p}
              className="num"
              readOnly={Boolean(ip)}
              required
              maxLength={45}
              value={address}
              onChange={(e) => {
                setAddress(e.target.value);
              }}
            />
          )}
        </Field>
        <Field label="Reason">
          {(p) => (
            <Textarea
              {...p}
              autoFocus
              required
              rows={2}
              minLength={3}
              maxLength={500}
              value={reason}
              onChange={(e) => {
                setReason(e.target.value);
              }}
            />
          )}
        </Field>
        <Field label="Watch for">
          {(p) => (
            <Select
              {...p}
              className="w-full"
              value={days}
              onChange={(e) => {
                setDays(e.target.value);
              }}
            >
              {current?.watch_expires_at && <option value="keep">Keep the current end date</option>}
              <option value="1">1 day</option>
              <option value="7">7 days</option>
              <option value="30">30 days</option>
              <option value="">Until removed</option>
            </Select>
          )}
        </Field>
        <Checkbox
          label="Also publish in the blocklist feed for the firewall"
          checked={blocked}
          onChange={(e) => {
            setBlocked(e.target.checked);
          }}
        />
        {watch.error && <FormError>{messageOf(watch.error)}</FormError>}
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={watch.isPending}>
            Save
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
