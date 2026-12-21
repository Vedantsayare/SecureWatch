import { useQueryClient } from "@tanstack/react-query";
import {
  type ReactNode,
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";

import { useToast } from "@/design/toast";
import { endSession } from "@/lib/api";
import { notifyBrowser } from "@/lib/browserNotifications";
import { type Handler, type Kind, LiveStream } from "@/lib/stream";
import type { Alert } from "@/lib/types";

interface Stats {
  events_per_minute: number;
  open_alerts: number;
}

const Context = createContext<{ stream: LiveStream; stats: Stats | null } | null>(null);

/** Query groups that a message makes stale, and how often they may be fetched again. */
const REFRESH: { kind: Kind; keys: string[]; every: number }[] = [
  { kind: "alert.created", keys: ["alerts", "alert", "incidents", "incident", "dashboard"], every: 400 },
  { kind: "alert.updated", keys: ["alerts", "alert", "dashboard"], every: 1500 },
  { kind: "incident.updated", keys: ["incidents", "incident"], every: 1500 },
  { kind: "event.batch", keys: ["dashboard"], every: 15_000 },
];

export function LiveProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const toast = useToast();
  const [stats, setStats] = useState<Stats | null>(null);
  const [stream] = useState(() => new LiveStream(endSession));
  const timers = useRef(new Map<string, ReturnType<typeof setTimeout>>());

  useEffect(() => {
    const pending = timers.current;
    const refresh = (key: string, delay: number) => {
      if (pending.has(key)) return;
      pending.set(
        key,
        setTimeout(() => {
          pending.delete(key);
          void client.invalidateQueries({ queryKey: [key] });
        }, delay),
      );
    };
    const off = [
      ...REFRESH.map(({ kind, keys, every }) =>
        stream.on(kind, () => {
          for (const key of keys) refresh(key, every);
        }),
      ),
      stream.on("stats", (data) => {
        setStats(data as Stats);
      }),
      stream.on("reset", () => void client.invalidateQueries()),
      stream.on("alert.created", (data) => {
        const alert = data as Alert;
        toast({
          key: alert.id,
          text: alert.title,
          detail: alert.source_ip ?? undefined,
          severity: alert.severity,
          to: `/alerts/${alert.id}`,
          sticky: alert.severity === "critical",
        });
        notifyBrowser(alert);
      }),
    ];
    stream.start();
    return () => {
      for (const stop of off) stop();
      for (const timer of pending.values()) clearTimeout(timer);
      pending.clear();
      stream.stop();
    };
  }, [client, stream, toast]);

  const value = useMemo(() => ({ stream, stats }), [stream, stats]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

function useLive() {
  const live = useContext(Context);
  if (!live) throw new Error("live data needs a LiveProvider");
  return live;
}

export function useLiveStatus() {
  const { stream, stats } = useLive();
  const status = useSyncExternalStore(stream.watch, () => stream.status);
  return { status, stats };
}

/** Runs the latest `handler` for every message of one kind. */
export function useLiveMessages(kind: Kind, handler: Handler) {
  const { stream } = useLive();
  const latest = useRef(handler);
  latest.current = handler;
  useEffect(
    () =>
      stream.on(kind, (data) => {
        latest.current(data);
      }),
    [stream, kind],
  );
}
