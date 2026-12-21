import { type FormEvent, type ReactNode, useState } from "react";
import { Navigate, useLocation, useSearchParams } from "react-router-dom";

import { useAuth } from "@/app/auth";
import { useTitle } from "@/app/title";
import { Wordmark } from "@/design/Logo";
import { Button, Field, FormError, Input } from "@/design/controls";
import { ApiError, api, messageOf } from "@/lib/api";
import { isAdminPath, safeNext } from "@/lib/next";

export function AuthFrame({ children }: { children: ReactNode }) {
  return (
    <main className="flex min-h-dvh flex-col items-center px-4 pt-[18vh] pb-12">
      <Wordmark large />
      <div className="mt-8 w-full max-w-[340px] rounded border bg-surface p-6">{children}</div>
    </main>
  );
}

/** Shown while we ask the server who is there. No product interface, no data. */
export function Checking() {
  return (
    <div role="status" className="flex min-h-dvh items-center justify-center text-table text-ink-2">
      One moment
    </div>
  );
}

export function LoginPage() {
  const { state } = useAuth();
  const [params] = useSearchParams();
  useTitle("Sign in");
  if (state.phase === "checking") return <Checking />;
  if (state.phase === "signed-in") {
    const next = safeNext(params.get("next"));
    return <Navigate to={isAdminPath(next) && state.me.role !== "admin" ? "/" : next} replace />;
  }
  return <SignIn ended={state.ended} />;
}

function SignIn({ ended }: { ended: boolean }) {
  const [token, setToken] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  return (
    <AuthFrame>
      {token ? (
        <CodeStep
          token={token}
          onExpired={(message) => {
            setToken(null);
            setNotice(message);
          }}
        />
      ) : (
        <PasswordStep notice={notice || (ended ? "Your session has ended. Sign in again." : "")} onCode={setToken} />
      )}
    </AuthFrame>
  );
}

function PasswordStep({ notice, onCode }: { notice: string; onCode: (token: string) => void }) {
  const { reload } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!username || !password) {
      setError("Enter your username and password.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const answer = await api.post<{ status: "ok" | "mfa_required"; mfa_token: string | null }>("/auth/login", {
        username,
        password,
      });
      if (answer.mfa_token) onCode(answer.mfa_token);
      else await reload();
    } catch (cause) {
      setError(messageOf(cause));
      setPassword("");
      setBusy(false);
    }
  };
  return (
    <form onSubmit={(e) => void submit(e)} noValidate className="space-y-4">
      <h1 className="text-lead font-medium">Sign in</h1>
      {notice && !error && <p className="text-table text-ink-2">{notice}</p>}
      <FormError>{error}</FormError>
      <Field label="Username">
        {(p) => (
          <Input
            {...p}
            name="username"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            autoFocus
            maxLength={64}
            value={username}
            onChange={(e) => {
              setUsername(e.target.value);
            }}
          />
        )}
      </Field>
      <Field label="Password">
        {(p) => (
          <Input
            {...p}
            type="password"
            name="password"
            autoComplete="current-password"
            maxLength={128}
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
            }}
          />
        )}
      </Field>
      <Button type="submit" variant="primary" busy={busy} className="w-full">
        {busy ? "Signing in" : "Sign in"}
      </Button>
    </form>
  );
}

function CodeStep({ token, onExpired }: { token: string; onExpired: (message: string) => void }) {
  const { reload } = useAuth();
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.post("/auth/mfa", { mfa_token: token, code });
      await reload();
    } catch (cause) {
      if (cause instanceof ApiError && cause.code === "mfa_expired") onExpired(cause.message);
      setError(messageOf(cause));
      setCode("");
      setBusy(false);
    }
  };
  return (
    <form onSubmit={(e) => void submit(e)} className="space-y-4">
      <h1 className="text-lead font-medium">Enter your code</h1>
      <p className="text-table text-ink-2">The six digits from your authenticator app.</p>
      <FormError>{error}</FormError>
      <CodeInput value={code} onChange={setCode} />
      <Button type="submit" variant="primary" busy={busy} disabled={code.length !== 6} className="w-full">
        Continue
      </Button>
      <button
        type="button"
        className="link text-table"
        onClick={() => {
          onExpired("");
        }}
      >
        Use another account
      </button>
    </form>
  );
}

export function CodeInput({ value, onChange }: { value: string; onChange: (code: string) => void }) {
  return (
    <Field label="Code">
      {(p) => (
        <Input
          {...p}
          inputMode="numeric"
          autoComplete="one-time-code"
          autoFocus
          maxLength={7}
          className="num text-lead tracking-[0.2em]"
          value={value}
          onChange={(e) => {
            onChange(e.target.value.replace(/\D/g, "").slice(0, 6));
          }}
        />
      )}
    </Field>
  );
}

export function RedirectToLogin() {
  const { pathname, search } = useLocation();
  const next = pathname === "/" && !search ? "" : `?next=${encodeURIComponent(pathname + search)}`;
  return <Navigate to={`/login${next}`} replace />;
}
