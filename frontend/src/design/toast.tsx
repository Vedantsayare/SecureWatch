import { X } from "@phosphor-icons/react";
import { type ReactNode, createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";

import type { Severity } from "@/lib/types";

import { SeverityMark } from "./badges";
import { IconButton } from "./controls";

export interface ToastInput {
  /** A second toast with the same key replaces the first. */
  key?: string;
  text: string;
  detail?: string;
  severity?: Severity;
  to?: string;
  sticky?: boolean;
}
interface Toast extends ToastInput {
  key: string;
}

const VISIBLE = 4;
const LIFETIME = 6000;

const Context = createContext<(toast: ToastInput) => void>(() => undefined);
export const useToast = () => useContext(Context);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const counter = useRef(0);
  const dismiss = useCallback((key: string) => {
    setToasts((list) => list.filter((t) => t.key !== key));
  }, []);
  const show = useCallback((toast: ToastInput) => {
    counter.current += 1;
    const key = toast.key ?? `t${String(counter.current)}`;
    setToasts((list) => [...list.filter((t) => t.key !== key), { ...toast, key }]);
  }, []);
  const shown = useMemo(() => toasts.slice(-VISIBLE), [toasts]);
  const hidden = toasts.length - shown.length;
  return (
    <Context.Provider value={show}>
      {children}
      <div
        role="region"
        aria-label="Notifications"
        aria-live="polite"
        className="fixed right-4 bottom-4 z-50 flex w-[340px] max-w-[calc(100vw-32px)] flex-col gap-2"
      >
        {hidden > 0 && (
          <button
            type="button"
            className="self-end rounded border bg-surface px-2 py-1 text-label text-ink-2 hover:text-ink"
            onClick={() => {
              setToasts([]);
            }}
          >
            {hidden} more · Dismiss all
          </button>
        )}
        {shown.map((toast) => (
          <ToastCard key={toast.key} toast={toast} dismiss={dismiss} />
        ))}
      </div>
    </Context.Provider>
  );
}

function ToastCard({ toast, dismiss }: { toast: Toast; dismiss: (key: string) => void }) {
  const [held, setHeld] = useState(false);
  useEffect(() => {
    if (toast.sticky || held) return;
    const timer = setTimeout(() => {
      dismiss(toast.key);
    }, LIFETIME);
    return () => {
      clearTimeout(timer);
    };
  }, [toast, held, dismiss]);
  return (
    <div
      data-testid="toast"
      onMouseEnter={() => {
        setHeld(true);
      }}
      onMouseLeave={() => {
        setHeld(false);
      }}
      className="flex items-start gap-2.5 rounded border border-line-strong bg-surface py-2.5 pr-1.5 pl-3 text-table"
    >
      {toast.severity && <SeverityMark severity={toast.severity} className="mt-[5px]" />}
      <div className="min-w-0 flex-1">
        <p className="break-words">{toast.text}</p>
        {toast.detail && <p className="num mt-0.5 truncate text-label text-ink-2">{toast.detail}</p>}
      </div>
      {toast.to && (
        <Link
          to={toast.to}
          className="link mt-px shrink-0"
          onClick={() => {
            dismiss(toast.key);
          }}
        >
          Open
        </Link>
      )}
      <IconButton
        label="Dismiss"
        className="-my-1"
        onClick={() => {
          dismiss(toast.key);
        }}
      >
        <X size={13} />
      </IconButton>
    </div>
  );
}
