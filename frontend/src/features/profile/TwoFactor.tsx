import { type FormEvent, useState } from "react";

import { useAuth, useMe } from "@/app/auth";
import { Button, Field, FormError, Input } from "@/design/controls";
import { Dialog, DialogActions } from "@/design/overlays";
import { Panel } from "@/design/states";
import { useToast } from "@/design/toast";
import { api, messageOf } from "@/lib/api";
import { useAction } from "@/lib/queries";

import { CodeInput } from "../auth/LoginPage";
import { MfaSetup } from "../auth/MfaSetup";

export function TwoFactor() {
  const me = useMe();
  const { reload } = useAuth();
  const toast = useToast();
  const [dialog, setDialog] = useState<"on" | "off" | null>(null);
  const close = () => {
    setDialog(null);
  };
  const done = (text: string) => () => {
    close();
    toast({ text });
    void reload();
  };
  return (
    <Panel title="Two-factor sign-in">
      <p className="mb-3 text-table text-ink-2">
        {me.mfa_enabled
          ? "On. You need a code from your authenticator app each time you sign in."
          : "Off. With it on, a stolen password alone is not enough to sign in as you."}
      </p>
      <Button
        onClick={() => {
          setDialog(me.mfa_enabled ? "off" : "on");
        }}
      >
        {me.mfa_enabled ? "Turn off" : "Set up"}
      </Button>
      {dialog === "on" && (
        <Dialog open title="Set up two-factor sign-in" onClose={close}>
          <MfaSetup onDone={done("Two-factor sign-in is on.")} />
        </Dialog>
      )}
      {dialog === "off" && <Disable onClose={close} onDone={done("Two-factor sign-in is off.")} />}
    </Panel>
  );
}

function Disable({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const disable = useAction((body: object) => api.post("/mfa/disable", body), []);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    disable.mutate({ password, code }, { onSuccess: onDone });
  };
  return (
    <Dialog open onClose={onClose} title="Turn off two-factor sign-in">
      <form onSubmit={submit} className="space-y-3">
        <Field label="Password">
          {(p) => (
            <Input
              {...p}
              type="password"
              autoComplete="current-password"
              required
              maxLength={128}
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
              }}
            />
          )}
        </Field>
        <CodeInput value={code} onChange={setCode} />
        {disable.error && <FormError>{messageOf(disable.error)}</FormError>}
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="danger" disabled={!password || code.length !== 6} busy={disable.isPending}>
            Turn off
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
