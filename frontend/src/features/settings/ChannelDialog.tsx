import { type FormEvent, useState } from "react";

import { Button, Field, FormError, Input, Select } from "@/design/controls";
import { Dialog, DialogActions } from "@/design/overlays";
import { api, messageOf } from "@/lib/api";
import { useAction } from "@/lib/queries";
import type { Channel } from "@/lib/types";

import { FORMATS } from "./formats";

export function ChannelDialog({ channel, onClose }: { channel?: Channel; onClose: () => void }) {
  const [kind, setKind] = useState<Channel["kind"]>(channel?.kind ?? "email");
  const [name, setName] = useState(channel?.name ?? "");
  const [target, setTarget] = useState(channel?.target ?? "");
  const [format, setFormat] = useState<Channel["format"]>(channel?.format ?? "securewatch");
  const [secret, setSecret] = useState("");
  const webhook = kind === "webhook";
  const save = useAction(
    (body: object) =>
      channel
        ? api.patch(`/notifications/channels/${channel.id}`, body)
        : api.post("/notifications/channels", { kind, ...body }),
    ["channels"],
  );
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate(
      {
        name: name.trim(),
        target: target.trim(),
        ...(webhook && { format }),
        ...(webhook && secret && { secret }),
      },
      { onSuccess: onClose },
    );
  };
  return (
    <Dialog open onClose={onClose} title={channel ? "Edit channel" : "Add a channel"}>
      <form onSubmit={submit} className="space-y-3" autoComplete="off">
        {!channel && (
          <Field label="Kind">
            {(p) => (
              <Select
                {...p}
                className="w-full"
                value={kind}
                onChange={(e) => {
                  setKind(e.target.value as Channel["kind"]);
                }}
              >
                <option value="email">E-mail</option>
                <option value="webhook">Webhook</option>
              </Select>
            )}
          </Field>
        )}
        <Field label="Name">
          {(p) => (
            <Input
              {...p}
              required
              maxLength={120}
              placeholder="On-call team"
              value={name}
              onChange={(e) => {
                setName(e.target.value);
              }}
            />
          )}
        </Field>
        <Field label={webhook ? "Address" : "E-mail address"}>
          {(p) => (
            <Input
              {...p}
              required
              type={webhook ? "url" : "email"}
              maxLength={500}
              placeholder={webhook ? "https://" : "team@example.com"}
              value={target}
              onChange={(e) => {
                setTarget(e.target.value);
              }}
            />
          )}
        </Field>
        {webhook && (
          <>
            <Field label="Format">
              {(p) => (
                <Select
                  {...p}
                  className="w-full"
                  value={format}
                  onChange={(e) => {
                    setFormat(e.target.value as Channel["format"]);
                  }}
                >
                  {Object.entries(FORMATS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field
              label="Signing secret"
              hint={
                channel?.has_secret
                  ? "One is set. Fill this in only to replace it."
                  : "Optional, at least 16 characters. The receiver uses it to check X-SecureWatch-Signature."
              }
            >
              {(p) => (
                <Input
                  {...p}
                  type="password"
                  autoComplete="new-password"
                  minLength={16}
                  maxLength={200}
                  value={secret}
                  onChange={(e) => {
                    setSecret(e.target.value);
                  }}
                />
              )}
            </Field>
          </>
        )}
        {save.error && <FormError>{messageOf(save.error)}</FormError>}
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={save.isPending}>
            Save channel
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
