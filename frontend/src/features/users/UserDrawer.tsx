import { type FormEvent, useState } from "react";

import { useMe } from "@/app/auth";
import { Button, Field, FormError, Input, Select } from "@/design/controls";
import { KeyValue, None, Time } from "@/design/data";
import { Confirm, Drawer } from "@/design/overlays";
import { useToast } from "@/design/toast";
import { api, messageOf } from "@/lib/api";
import { useAction } from "@/lib/queries";
import type { Role, User } from "@/lib/types";

import { DrawerSection } from "../alerts/AlertDrawer";
import { PASSWORD_HINT, isLocked } from "./account";

export function UserDrawer({ user, onClose }: { user: User; onClose: () => void }) {
  const me = useMe();
  const toast = useToast();
  const [asking, setAsking] = useState<"active" | "mfa" | null>(null);
  const update = useAction((patch: object) => api.patch<User>(`/users/${user.id}`, patch), ["users", "people"]);
  const unlock = useAction(() => api.post(`/users/${user.id}/unlock`), ["users"]);
  const self = me.id === user.id;
  return (
    <Drawer open onClose={onClose} title={user.username}>
      <KeyValue
        rows={[
          ["Account", user.is_active ? (isLocked(user) ? "Locked" : "Active") : "Deactivated"],
          ["Last sign-in", user.last_login_at ? <Time at={user.last_login_at} exact /> : <None>Never</None>],
          ["Created", <Time key="c" at={user.created_at} exact />],
          ["Failed attempts", String(user.failed_login_count)],
          ["Two-factor", user.mfa_enabled ? "On" : "Off"],
        ]}
      />
      {isLocked(user) && user.locked_until && (
        <div className="mt-4 flex items-center justify-between gap-4 border-l-[3px] border-fill-high bg-high-bg py-2 pr-2 pl-3 text-table">
          <span>
            Too many failed sign-ins. The lock ends <Time at={user.locked_until} />.
          </span>
          <Button size="sm" busy={unlock.isPending} onClick={() => unlock.mutate(undefined)}>
            Unlock now
          </Button>
        </div>
      )}
      <DrawerSection title="Details">
        <EditForm
          user={user}
          self={self}
          save={(patch) =>
            update.mutateAsync(patch).then(() => {
              toast({ text: "Saved." });
            })
          }
        />
      </DrawerSection>
      <DrawerSection title="New password">
        <PasswordForm
          save={(password) =>
            update.mutateAsync({ password }).then(() => {
              toast({ text: `${user.username} has a new password and is signed out everywhere.` });
            })
          }
        />
      </DrawerSection>
      <DrawerSection title="Access">
        <div className="flex flex-wrap gap-2">
          {user.mfa_enabled && (
            <Button
              onClick={() => {
                setAsking("mfa");
              }}
            >
              Reset two-factor
            </Button>
          )}
          {user.is_active ? (
            <Button
              variant="danger"
              disabled={self}
              onClick={() => {
                setAsking("active");
              }}
            >
              Deactivate account
            </Button>
          ) : (
            <Button onClick={() => void update.mutateAsync({ is_active: true })}>Activate account</Button>
          )}
        </div>
        {self && <p className="mt-2 text-label text-ink-2">You cannot deactivate your own account.</p>}
      </DrawerSection>
      {asking === "active" && (
        <Confirm
          title={`Deactivate ${user.username}?`}
          action="Deactivate"
          onConfirm={() => update.mutateAsync({ is_active: false })}
          onClose={() => {
            setAsking(null);
          }}
        >
          All their sessions end now and they cannot sign in. Their work and history stay.
        </Confirm>
      )}
      {asking === "mfa" && (
        <Confirm
          title={`Reset two-factor sign-in for ${user.username}?`}
          action="Reset"
          onConfirm={() => update.mutateAsync({ reset_mfa: true })}
          onClose={() => {
            setAsking(null);
          }}
        >
          Do this only after you have checked, outside this system, that the request comes from them.
        </Confirm>
      )}
    </Drawer>
  );
}

function EditForm({ user, self, save }: { user: User; self: boolean; save: (patch: object) => Promise<void> }) {
  const [name, setName] = useState(user.full_name);
  const [email, setEmail] = useState(user.email);
  const [role, setRole] = useState<Role>(user.role);
  const [error, setError] = useState("");
  const patch = {
    ...(name !== user.full_name && { full_name: name }),
    ...(email !== user.email && { email }),
    ...(role !== user.role && { role }),
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setError("");
    save(patch).catch((cause: unknown) => {
      setError(messageOf(cause));
    });
  };
  return (
    <form onSubmit={submit} className="space-y-3">
      <Field label="Full name">
        {(p) => (
          <Input
            {...p}
            required
            maxLength={120}
            value={name}
            onChange={(e) => {
              setName(e.target.value);
            }}
          />
        )}
      </Field>
      <Field label="E-mail">
        {(p) => (
          <Input
            {...p}
            type="email"
            required
            value={email}
            onChange={(e) => {
              setEmail(e.target.value);
            }}
          />
        )}
      </Field>
      <Field label="Role" hint={self ? "Another administrator has to change your own role." : undefined}>
        {(p) => (
          <Select
            {...p}
            className="w-full"
            disabled={self}
            value={role}
            onChange={(e) => {
              setRole(e.target.value as Role);
            }}
          >
            <option value="analyst">Analyst</option>
            <option value="admin">Administrator</option>
          </Select>
        )}
      </Field>
      <FormError>{error}</FormError>
      <Button type="submit" variant="primary" disabled={Object.keys(patch).length === 0}>
        Save changes
      </Button>
    </form>
  );
}

function PasswordForm({ save }: { save: (password: string) => Promise<void> }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setError("");
    save(password)
      .then(() => {
        setPassword("");
      })
      .catch((cause: unknown) => {
        setError(messageOf(cause));
      });
  };
  return (
    <form onSubmit={submit} className="space-y-3">
      <Field label="Password" hint={PASSWORD_HINT} error={error}>
        {(p) => (
          <Input
            {...p}
            type="password"
            autoComplete="new-password"
            maxLength={128}
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
            }}
          />
        )}
      </Field>
      <Button type="submit" disabled={!password}>
        Set password
      </Button>
    </form>
  );
}
