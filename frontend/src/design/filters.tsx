import { CaretDown, X } from "@phosphor-icons/react";
import * as Popover from "@radix-ui/react-popover";
import { type ReactNode, useEffect, useRef, useState } from "react";

import { resolveFrom } from "@/lib/format";

import { Button, Checkbox, Field, IconButton, Input } from "./controls";
import { cx } from "./cx";

export function FilterBar({
  children,
  onReset,
  aside,
}: {
  children: ReactNode;
  onReset?: (() => void) | false;
  aside?: ReactNode;
}) {
  return (
    <div role="search" className="flex flex-wrap items-center gap-2">
      {children}
      {onReset && (
        <Button variant="quiet" onClick={onReset}>
          Clear filters
        </Button>
      )}
      {aside && <div className="ml-auto flex items-center gap-2">{aside}</div>}
    </div>
  );
}

const PANEL = "z-40 rounded border border-line-strong bg-surface p-2 outline-none";

function Trigger({ label, value, onClear }: { label: string; value: string; onClear: () => void }) {
  return (
    <span
      className={cx(
        "inline-flex h-8 items-center rounded border bg-surface text-table",
        value ? "border-ink-2" : "border-line-strong hover:border-ink-3",
      )}
    >
      <Popover.Trigger className="inline-flex h-full items-center gap-1.5 rounded px-2.5">
        <span className={value ? "text-ink-2" : ""}>{label}</span>
        {value ? <span className="max-w-44 truncate font-medium">{value}</span> : <CaretDown size={11} />}
      </Popover.Trigger>
      {value && (
        <IconButton label={`Clear ${label.toLowerCase()}`} className="-ml-1.5" onClick={onClear}>
          <X size={12} />
        </IconButton>
      )}
    </span>
  );
}

export function MultiSelect<T extends string>({
  label,
  options,
  value,
  onChange,
  render,
}: {
  label: string;
  options: readonly T[];
  value: T[];
  onChange: (value: T[]) => void;
  render: (option: T) => ReactNode;
}) {
  const [first] = value;
  const text = !first ? "" : value.length === 1 ? null : `${String(value.length)} selected`;
  return (
    <Popover.Root>
      <Trigger
        label={label}
        value={text ?? textOf(render(first as T), first as T)}
        onClear={() => {
          onChange([]);
        }}
      />
      <Popover.Portal>
        <Popover.Content align="start" sideOffset={4} className={cx(PANEL, "max-h-80 min-w-48 overflow-y-auto")}>
          <fieldset>
            <legend className="sr-only">{label}</legend>
            {options.map((option) => (
              <Checkbox
                key={option}
                className="rounded px-1.5 py-1 hover:bg-hover"
                checked={value.includes(option)}
                onChange={(e) => {
                  onChange(e.target.checked ? [...value, option] : value.filter((v) => v !== option));
                }}
                label={render(option)}
              />
            ))}
          </fieldset>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function textOf(node: ReactNode, fallback: string): string {
  return typeof node === "string" ? node : fallback.charAt(0).toUpperCase() + fallback.slice(1);
}

const PRESETS = [
  ["Last hour", 1],
  ["Last 24 hours", 24],
  ["Last 7 days", 168],
  ["Last 14 days", 336],
] as const;

const toLocal = (iso: string) => {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};
const toIso = (local: string) => (local ? new Date(local).toISOString() : "");

export function DateRange({
  from,
  to,
  onChange,
}: {
  from: string;
  to: string;
  onChange: (range: { from: string; to: string }) => void;
}) {
  const [open, setOpen] = useState(false);
  const preset = PRESETS.find(([, hours]) => from === `${String(hours)}h`);
  const custom = [toLocal(from), toLocal(to)].map((v) => v.replace("T", " "));
  const value =
    preset && !to ? preset[0] : from || to ? `${custom[0] || "start"} to ${custom[1] || "now"}` : "";
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Trigger
        label="Time"
        value={value}
        onClear={() => {
          onChange({ from: "", to: "" });
        }}
      />
      <Popover.Portal>
        <Popover.Content align="start" sideOffset={4} className={cx(PANEL, "w-60")}>
          {PRESETS.map(([name, hours]) => (
            <button
              key={name}
              type="button"
              className="block w-full rounded px-1.5 py-1 text-left text-table hover:bg-hover"
              onClick={() => {
                onChange({ from: `${String(hours)}h`, to: "" });
                setOpen(false);
              }}
            >
              {name}
            </button>
          ))}
          <div className="mt-2 space-y-2 border-t px-1.5 pt-2 pb-1">
            <Field label="From">
              {(p) => (
                <Input
                  {...p}
                  type="datetime-local"
                  value={toLocal(resolveFrom(from))}
                  onChange={(e) => {
                    onChange({ from: toIso(e.target.value), to });
                  }}
                />
              )}
            </Field>
            <Field label="To">
              {(p) => (
                <Input
                  {...p}
                  type="datetime-local"
                  value={toLocal(to)}
                  onChange={(e) => {
                    onChange({ from, to: toIso(e.target.value) });
                  }}
                />
              )}
            </Field>
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

/** Text filter that waits for a pause in typing. "/" puts the cursor in the one marked `hotkey`. */
export function SearchInput({
  value,
  onChange,
  label,
  placeholder,
  hotkey,
  className = "w-44",
  mono,
}: {
  value: string;
  onChange: (value: string) => void;
  label: string;
  placeholder: string;
  hotkey?: boolean;
  className?: string;
  mono?: boolean;
}) {
  const [text, setText] = useState(value);
  const ref = useRef<HTMLInputElement>(null);
  const sent = useRef(value);
  useEffect(() => {
    if (value !== sent.current) {
      sent.current = value;
      setText(value);
    }
  }, [value]);
  useEffect(() => {
    if (text === sent.current) return;
    const timer = setTimeout(() => {
      sent.current = text;
      onChange(text);
    }, 250);
    return () => {
      clearTimeout(timer);
    };
  }, [text, onChange]);
  useEffect(() => {
    if (!hotkey) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "/" || isTyping(e.target)) return;
      e.preventDefault();
      ref.current?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
    };
  }, [hotkey]);
  return (
    <span className={cx("relative", className)}>
      <Input
        ref={ref}
        type="search"
        aria-label={label}
        placeholder={placeholder}
        maxLength={200}
        value={text}
        className={mono ? "num" : undefined}
        onChange={(e) => {
          setText(e.target.value);
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") e.currentTarget.blur();
        }}
      />
      {hotkey && !text && (
        <kbd className="num pointer-events-none absolute top-1.5 right-2 rounded border px-1.5 text-th text-ink-2">
          /
        </kbd>
      )}
    </span>
  );
}

export function isTyping(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && Boolean(target.closest("input, textarea, select, [contenteditable]"));
}

export function Segmented<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: readonly { value: T; label: string; count?: number }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex h-8 divide-x divide-line rounded border border-line-strong bg-surface">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={o.value === value}
          onClick={() => {
            onChange(o.value);
          }}
          className={cx(
            "inline-flex items-center gap-1.5 px-3 text-table whitespace-nowrap",
            o.value === value ? "bg-accent-tint font-medium text-accent" : "text-ink-2 hover:text-ink",
          )}
        >
          {o.label}
          {o.count !== undefined && <span className="num text-label">{o.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Pagination({
  page,
  pageSize,
  total,
  onChange,
  noun,
}: {
  page: number;
  pageSize: number;
  total: number;
  onChange: (page: number) => void;
  noun: string;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const format = (n: number) => n.toLocaleString("en-US");
  return (
    <nav aria-label="Pages" className="flex h-11 items-center justify-between gap-4 border-t px-4 text-label text-ink-2">
      <span>
        <span className="num">
          {format(from)}–{format(Math.min(page * pageSize, total))}
        </span>{" "}
        of <span className="num">{format(total)}</span> {noun}
      </span>
      <span className="flex items-center gap-2">
        <Button
          size="sm"
          disabled={page <= 1}
          onClick={() => {
            onChange(page - 1);
          }}
        >
          Previous
        </Button>
        <span className="px-1">
          Page <span className="num">{format(page)}</span> of <span className="num">{format(pages)}</span>
        </span>
        <Button
          size="sm"
          disabled={page >= pages}
          onClick={() => {
            onChange(page + 1);
          }}
        >
          Next
        </Button>
      </span>
    </nav>
  );
}
