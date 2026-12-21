import { useQuery } from "@tanstack/react-query";
import qrcode from "qrcode-generator";
import { type FormEvent, useMemo, useState } from "react";

import { useAuth } from "@/app/auth";
import { useTitle } from "@/app/title";
import { Button, FormError } from "@/design/controls";
import { CopyButton } from "@/design/data";
import { ErrorState, Skeleton } from "@/design/states";
import { api, messageOf } from "@/lib/api";

import { AuthFrame, CodeInput } from "./LoginPage";

/** Drawn as an SVG path, because the content policy allows no generated images. */
function QrCode({ text }: { text: string }) {
  const { path, size } = useMemo(() => {
    const qr = qrcode(0, "M");
    qr.addData(text);
    qr.make();
    const n = qr.getModuleCount();
    let d = "";
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (qr.isDark(y, x)) d += `M${String(x)} ${String(y)}h1v1h-1z`;
    return { path: d, size: n };
  }, [text]);
  return (
    <svg
      role="img"
      aria-label="QR code for your authenticator app"
      viewBox={`-3 -3 ${String(size + 6)} ${String(size + 6)}`}
      shapeRendering="crispEdges"
      className="size-44 rounded border bg-[#fff]"
    >
      <path d={path} fill="#111" />
    </svg>
  );
}

export function MfaSetup({ onDone }: { onDone: () => void }) {
  const setup = useQuery({
    queryKey: ["mfa-setup"],
    queryFn: () => api.post<{ secret: string; otpauth_uri: string }>("/mfa/setup"),
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
  });
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.post("/mfa/verify", { code });
      onDone();
    } catch (cause) {
      setError(messageOf(cause));
      setCode("");
      setBusy(false);
    }
  };
  if (setup.error) return <ErrorState error={setup.error} retry={() => void setup.refetch()} />;
  return (
    <form onSubmit={(e) => void submit(e)} className="space-y-4">
      <p className="text-table text-ink-2">Scan this with an authenticator app, then enter the code it shows.</p>
      {setup.data ? <QrCode text={setup.data.otpauth_uri} /> : <Skeleton className="size-44" />}
      <div className="text-label text-ink-2">
        <p>No camera? Enter this key by hand:</p>
        <p className="num mt-1 break-all text-ink">{setup.data?.secret.match(/.{1,4}/g)?.join(" ")}</p>
        {setup.data && <CopyButton text={setup.data.secret} label="Copy key" />}
      </div>
      <FormError>{error}</FormError>
      <CodeInput value={code} onChange={setCode} />
      <Button type="submit" variant="primary" busy={busy} disabled={code.length !== 6}>
        Turn on two-factor sign-in
      </Button>
    </form>
  );
}

/** For accounts that must have a second factor before they may see anything else. */
export function RequiredMfaPage() {
  const { reload, signOut } = useAuth();
  useTitle("Set up two-factor sign-in");
  return (
    <AuthFrame>
      <h1 className="mb-3 text-lead font-medium">Two-factor sign-in is required</h1>
      <MfaSetup onDone={() => void reload()} />
      <button type="button" className="link mt-4 text-table" onClick={() => void signOut()}>
        Sign out
      </button>
    </AuthFrame>
  );
}
