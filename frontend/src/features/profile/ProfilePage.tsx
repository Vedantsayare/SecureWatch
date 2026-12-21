import { useQuery } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { useAuth, useMe } from "@/app/auth";
import { useTitle } from "@/app/title";
import { Button, Field, FormError, Input } from "@/design/controls";
import { KeyValue, None, Time } from "@/design/data";
import { ErrorState, Panel, SkeletonRows } from "@/design/states";
import { useToast } from "@/design/toast";
import { api, messageOf } from "@/lib/api";
import * as browser from "@/lib/browserNotifications";
import { useAction } from "@/lib/queries";
import type { SessionRow } from "@/lib/types";

import { PASSWORD_HINT } from "../users/account";
import { TwoFactor } from "./TwoFactor";

export default function ProfilePage() {
  useTitle("Profile and security");
  const me = useMe();
  return (
    <div className="mx-auto max-w-[1100px] space-y-5">
      <div className="grid grid-cols-2 items-start gap-5 max-lg:grid-cols-1">
        <div className="space-y-5">
          <Panel title="Account">
            <KeyValue
              rows={[
                ["Username", me.username],
                ["Name", me.full_name],
                ["E-mail", me.email],
                ["Role", me.role === "admin" ? "Administrator" : "Analyst"],
                ["Last sign-in", me.last_login_at ? <Time at={me.last_login_at} exact /> : <None />],
              ]}
            />
          </Panel>
          <TwoFactor />
        </div>
        <div className="space-y-5">
          <Password />
          <BrowserNotifications />
        </div>
      </div>
      <Sessions />
    </div>
  );
}

function Password() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const toast = useToast();
  const change = useAction((body: object) => api.post("/auth/password", body), ["sessions"]);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    change.mutate(
      { current_password: current, new_password: next },
      {
        onSuccess: () => {
          setCurrent("");
          setNext("");
          toast({ text: "Password changed. Your other sessions have ended." });
        },
      },
    );
  };
  return (
    <Panel title="Password">
      <form onSubmit={submit} className="space-y-3">
        <Field label="Current password">
          {(p) => (
            <Input
              {...p}
              type="password"
              autoComplete="current-password"
              required
              maxLength={128}
              value={current}
              onChange={(e) => {
                setCurrent(e.target.value);
              }}
            />
          )}
        </Field>
        <Field label="New password" hint={PASSWORD_HINT}>
          {(p) => (
            <Input
              {...p}
              type="password"
              autoComplete="new-password"
              required
              maxLength={128}
              value={next}
              onChange={(e) => {
                setNext(e.target.value);
              }}
            />
          )}
        </Field>
        {change.error && <FormError>{messageOf(change.error)}</FormError>}
        <Button type="submit" disabled={!current || !next} busy={change.isPending}>
          Change password
        </Button>
      </form>
    </Panel>
  );
}

function BrowserNotifications() {
  const [on, setOn] = useState(browser.enabled);
  const [refused, setRefused] = useState(false);
  return (
    <Panel title="Browser notifications">
      <p className="mb-3 text-table text-ink-2">
        {!browser.supported()
          ? "This browser does not support notifications."
          : refused
            ? "The browser blocks notifications for this site. Allow them in its site settings, then try again."
            : on
              ? "On in this browser, for critical and high alerts while this tab is in the background."
              : "Off. You can be told about critical and high alerts while this tab is in the background."}
      </p>
      {browser.supported() && (
        <Button
          onClick={() => {
            if (on) {
              browser.disable();
              setOn(false);
              return;
            }
            void browser.enable().then((granted) => {
              setOn(granted);
              setRefused(!granted);
            });
          }}
        >
          {on ? "Turn off" : "Turn on"}
        </Button>
      )}
    </Panel>
  );
}

function describeAgent(agent: string): string {
  const name = agent.includes("Edg/") ? "Edge" : (/(Firefox|Chrome|Safari)\//.exec(agent)?.[1] ?? agent.slice(0, 40));
  const system = /(Windows|Mac OS X|Android|iPhone|Linux)/.exec(agent)?.[1]?.replace("Mac OS X", "macOS");
  return system ? `${name} on ${system}` : name || "Unknown browser";
}

function Sessions() {
  const toast = useToast();
  const { signOut } = useAuth();
  const { data, error, refetch } = useQuery({
    queryKey: ["sessions"],
    queryFn: () => api.get<SessionRow[]>("/sessions"),
  });
  const revoke = useAction((id: string) => api.delete(`/sessions/${id}`), ["sessions"]);
  const end = (session: SessionRow) => {
    if (session.current) {
      void signOut();
      return;
    }
    revoke.mutate(session.id, {
      onSuccess: () => {
        toast({ text: "That session has ended." });
      },
      onError: (e) => {
        toast({ text: messageOf(e) });
      },
    });
  };
  return (
    <Panel flush title="Where you are signed in">
      {error && !data ? (
        <ErrorState error={error} retry={() => void refetch()} />
      ) : !data ? (
        <SkeletonRows rows={2} />
      ) : (
        <ul className="divide-y divide-line">
          {data.map((s) => (
            <li key={s.id} className="flex h-11 items-center gap-4 px-4 text-table">
              <span className="min-w-0 flex-1 truncate" title={s.user_agent}>
                {describeAgent(s.user_agent)}
                {s.current && <span className="text-ink-2"> · this session</span>}
              </span>
              <span className="num w-36">{s.ip}</span>
              <span className="w-36 text-ink-2">
                Used <Time at={s.last_seen_at} />
              </span>
              <Button
                size="sm"
                className="w-24"
                onClick={() => {
                  end(s);
                }}
              >
                {s.current ? "Sign out" : "End session"}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
