import { Check, Copy } from "@phosphor-icons/react";
import { type ReactNode, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Link } from "react-router-dom";

import { absolute, relative, zone } from "@/lib/format";

import { cx } from "./cx";

let now = Date.now();
const tickers = new Set<() => void>();
let timer: ReturnType<typeof setInterval> | undefined;

/** One clock for every relative time on the page. */
function subscribe(listener: () => void) {
  tickers.add(listener);
  timer ??= setInterval(() => {
    now = Date.now();
    for (const tick of tickers) tick();
  }, 5000);
  return () => {
    tickers.delete(listener);
    if (tickers.size === 0) {
      clearInterval(timer);
      timer = undefined;
    }
  };
}

export function useNow(): number {
  return useSyncExternalStore(subscribe, () => now);
}

export function Time({ at, exact = false, className }: { at: string; exact?: boolean; className?: string }) {
  const clock = useNow();
  const full = absolute(at);
  return (
    <time
      dateTime={at}
      title={exact ? zone(at) : `${full} ${zone(at)}`}
      className={cx("whitespace-nowrap", exact && "num", className)}
    >
      {exact ? full : relative(at, Math.max(clock, Date.now()))}
    </time>
  );
}

export function useCopy(): [boolean, (text: string) => void] {
  const [copied, setCopied] = useState(false);
  const timeout = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(
    () => () => {
      clearTimeout(timeout.current);
    },
    [],
  );
  return [
    copied,
    (text) => {
      void navigator.clipboard.writeText(text).then(() => {
        setCopied(true);
        clearTimeout(timeout.current);
        timeout.current = setTimeout(() => {
          setCopied(false);
        }, 1400);
      });
    },
  ];
}

/** Click copies the address; the arrow beside it opens the profile. */
export function Ip({ ip, link = true, className }: { ip: string; link?: boolean; className?: string }) {
  const [copied, copy] = useCopy();
  return (
    <span className={cx("group/ip inline-flex items-center gap-1.5", className)}>
      {link ? (
        <Link to={`/ips/${encodeURIComponent(ip)}`} className="num text-table hover:underline">
          {ip}
        </Link>
      ) : (
        <span className="num text-table">{ip}</span>
      )}
      <button
        type="button"
        aria-label={copied ? "Copied" : `Copy ${ip}`}
        title="Copy address"
        onClick={(e) => {
          e.stopPropagation();
          copy(ip);
        }}
        className={cx(
          "inline-flex items-center text-ink-2 hover:text-ink focus-visible:opacity-100",
          copied ? "text-live opacity-100" : "opacity-0 group-hover/ip:opacity-100",
        )}
      >
        {copied ? <Check size={12} /> : <Copy size={12} />}
      </button>
    </span>
  );
}

export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [copied, copy] = useCopy();
  return (
    <button
      type="button"
      onClick={() => {
        copy(text);
      }}
      className="inline-flex items-center gap-1 rounded text-label text-ink-2 hover:text-ink"
    >
      {copied ? <Check size={12} /> : <Copy size={12} />}
      {copied ? "Copied" : label}
    </button>
  );
}

export function KeyValue({ rows, className }: { rows: [string, ReactNode][]; className?: string }) {
  return (
    <dl className={cx("grid grid-cols-[132px_minmax(0,1fr)] gap-y-1.5 text-table", className)}>
      {rows.map(([key, value]) => (
        <div key={key} className="contents">
          <dt className="text-ink-2">{key}</dt>
          <dd className="min-w-0 break-words">{value ?? <None />}</dd>
        </div>
      ))}
    </dl>
  );
}

export function None({ children = "None" }: { children?: ReactNode }) {
  return <span className="text-ink-2">{children}</span>;
}

/** Text written by whoever sent the event. Always rendered as text. */
export function Payload({ children }: { children: string }) {
  return (
    <pre className="num max-h-72 overflow-auto rounded border bg-bg p-3 text-label leading-5 break-all whitespace-pre-wrap">
      {children}
    </pre>
  );
}
