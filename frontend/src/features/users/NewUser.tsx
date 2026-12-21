import { type FormEvent, useState } from "react";

import { Button, Field, FormError, Input, Select } from "@/design/controls";
import { Dialog, DialogActions } from "@/design/overlays";
import { useToast } from "@/design/toast";
import { ApiError, api, messageOf } from "@/lib/api";
import { useAction } from "@/lib/queries";
import type { Role, User } from "@/lib/types";

import { PASSWORD_HINT } from "./account";

export function NewUser({ onClose }: { onClose: () => void }) {
  const [form, setForm] = useState({ username: "", full_name: "", email: "", role: "analyst" as Role, password: "" });
  const toast = useToast();
  const create = useAction((body: typeof form) => api.post<User>("/users", body), ["users", "people"]);
  const errorFor = (field: string) =>
    create.error instanceof ApiError ? create.error.fields.find((f) => f.field.endsWith(field))?.message : undefined;
  const text = (key: "username" | "full_name" | "email" | "password") => ({
    value: form[key],
    onChange: (e: { target: { value: string } }) => {
      setForm((f) => ({ ...f, [key]: e.target.value }));
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    create.mutate(form, {
      onSuccess: () => {
        toast({ text: `${form.username} can now sign in.` });
        onClose();
      },
    });
  };
  const shown = create.error instanceof ApiError && create.error.fields.length > 0;
  return (
    <Dialog open onClose={onClose} title="Add a user">
      <form onSubmit={submit} className="space-y-3" autoComplete="off">
        <Field label="Username" error={errorFor("username")}>
          {(p) => <Input {...p} autoFocus required maxLength={64} autoCapitalize="none" spellCheck={false} {...text("username")} />}
        </Field>
        <Field label="Full name" error={errorFor("full_name")}>
          {(p) => <Input {...p} required maxLength={120} {...text("full_name")} />}
        </Field>
        <Field label="E-mail" error={errorFor("email")}>
          {(p) => <Input {...p} type="email" required maxLength={254} {...text("email")} />}
        </Field>
        <Field label="Role" hint="Analysts handle alerts. Administrators also manage rules, sensors and users.">
          {(p) => (
            <Select
              {...p}
              className="w-full"
              value={form.role}
              onChange={(e) => {
                setForm((f) => ({ ...f, role: e.target.value as Role }));
              }}
            >
              <option value="analyst">Analyst</option>
              <option value="admin">Administrator</option>
            </Select>
          )}
        </Field>
        <Field label="First password" hint={PASSWORD_HINT} error={errorFor("password")}>
          {(p) => (
            <Input {...p} type="password" autoComplete="new-password" required maxLength={128} {...text("password")} />
          )}
        </Field>
        {create.error && !shown && <FormError>{messageOf(create.error)}</FormError>}
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={create.isPending}>
            Add user
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
