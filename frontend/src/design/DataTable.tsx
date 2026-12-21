import { ArrowDown, ArrowUp } from "@phosphor-icons/react";
import { type ColumnDef, type RowData, flexRender, getCoreRowModel, useReactTable } from "@tanstack/react-table";
import { type KeyboardEvent, type MouseEvent, type ReactNode, useEffect, useRef, useState } from "react";

import type { Severity } from "@/lib/types";

import { FILL } from "./badges";
import { cx } from "./cx";
import { isTyping } from "./filters";
import { ErrorState, SkeletonRows } from "./states";

declare module "@tanstack/react-table" {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  interface ColumnMeta<TData extends RowData, TValue> {
    /** CSS width; one column without a width takes what is left. */
    width?: string;
    align?: "right";
    /** Hidden on windows narrower than this. */
    from?: "lg" | "xl";
    /** Name of the column in the API's `sort` parameter. */
    sort?: string;
  }
}

const FROM = { lg: "max-lg:hidden", xl: "max-xl:hidden" };
/** One array for every table while loading. A new one on each render made the table reset itself. */
const NO_ROWS: never[] = [];

export interface Sort {
  key: string;
  order: string;
  onChange: (key: string, order: "asc" | "desc") => void;
}

interface Props<T> {
  label: string;
  columns: ColumnDef<T>[];
  rows: T[] | undefined;
  rowId: (row: T) => string;
  severity?: (row: T) => Severity;
  onOpen?: (row: T) => void;
  selected?: string | null;
  isNew?: (row: T) => boolean;
  sort?: Sort;
  error?: unknown;
  retry?: () => void;
  empty: ReactNode;
  skeleton?: number;
  /** Extra single-key actions on the highlighted row. Turns on j, k and Enter for the page. */
  keys?: Record<string, (row: T) => void>;
  dimmed?: boolean;
}

export function DataTable<T>(props: Props<T>) {
  const { columns, rows, rowId, onOpen, keys, selected } = props;
  const table = useReactTable({
    data: rows ?? NO_ROWS,
    columns,
    getCoreRowModel: getCoreRowModel(),
    getRowId: rowId,
    // Paging and sorting happen on the server. The table must not reset state it does not use.
    autoResetAll: false,
  });
  const body = useRef<HTMLTableSectionElement>(null);
  const [active, setActive] = useState<string | null>(null);
  const modelRows = table.getRowModel().rows;
  const index = Math.max(
    0,
    modelRows.findIndex((r) => r.id === (selected ?? active)),
  );

  const move = (to: number) => {
    const row = modelRows[Math.max(0, Math.min(modelRows.length - 1, to))];
    if (!row) return;
    setActive(row.id);
    body.current?.querySelector<HTMLElement>(`[data-row="${CSS.escape(row.id)}"]`)?.focus();
    // While a drawer is open, moving through the list moves the drawer along.
    if (selected && onOpen) onOpen(row.original);
  };

  const onKey = (e: globalThis.KeyboardEvent | KeyboardEvent) => {
    if (e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return;
    if (document.querySelector("[aria-modal='true'], [role='menu']")) return;
    const row = modelRows[index];
    if (e.key === "j" || e.key === "ArrowDown") move(active || selected ? index + 1 : 0);
    else if (e.key === "k" || e.key === "ArrowUp") move(index - 1);
    else if (e.key === "Enter" && row && onOpen && !(e.target as HTMLElement).closest("a, button")) onOpen(row.original);
    else if (keys?.[e.key] && row && (active ?? selected)) keys[e.key]?.(row.original);
    else return;
    e.preventDefault();
  };
  const latest = useRef(onKey);
  latest.current = onKey;
  useEffect(() => {
    if (!keys) return;
    const listener = (e: globalThis.KeyboardEvent) => {
      if (["ArrowDown", "ArrowUp"].includes(e.key) && !body.current?.contains(e.target as Node)) return;
      latest.current(e);
    };
    window.addEventListener("keydown", listener);
    return () => {
      window.removeEventListener("keydown", listener);
    };
  }, [Boolean(keys)]); // eslint-disable-line react-hooks/exhaustive-deps

  if (props.error && !rows) return <ErrorState error={props.error} retry={props.retry ?? (() => undefined)} />;
  if (!rows) return <SkeletonRows rows={props.skeleton ?? 12} />;
  if (rows.length === 0) return <>{props.empty}</>;

  return (
    <div className={cx("max-md:overflow-x-auto", props.dimmed && "opacity-60")} aria-busy={props.dimmed}>
      <table className="w-full table-fixed border-separate border-spacing-0 text-table max-md:min-w-[720px]" aria-label={props.label}>
        <thead>
          <tr>
            {table.getFlatHeaders().map((header) => {
              const meta = header.column.columnDef.meta;
              return (
                <HeaderCell key={header.id} meta={meta} sort={props.sort}>
                  {flexRender(header.column.columnDef.header, header.getContext())}
                </HeaderCell>
              );
            })}
          </tr>
        </thead>
        <tbody ref={body} onKeyDown={keys ? undefined : onKey}>
          {modelRows.map((row, i) => (
            <tr
              key={row.id}
              data-row={row.id}
              tabIndex={onOpen ? (i === index ? 0 : -1) : undefined}
              aria-selected={selected === row.id || undefined}
              onFocus={(e) => {
                if (e.target === e.currentTarget) setActive(row.id);
              }}
              onClick={(e) => {
                if (onOpen && !isControl(e)) onOpen(row.original);
              }}
              className={cx(
                "group/row outline-offset-[-2px]",
                onOpen && "cursor-pointer",
                selected === row.id ? "bg-accent-tint" : onOpen && "hover:bg-hover",
                props.isNew?.(row.original) && "animate-new",
              )}
            >
              {row.getVisibleCells().map((cell, c) => {
                const meta = cell.column.columnDef.meta;
                return (
                  <td
                    key={cell.id}
                    className={cx(
                      "relative h-9 truncate border-b px-2 group-last/row:border-b-0 first:pl-4 last:pr-4",
                      meta?.align === "right" && "num text-right",
                      meta?.from && FROM[meta.from],
                    )}
                  >
                    {c === 0 && props.severity && (
                      <span
                        aria-hidden="true"
                        className={cx("absolute inset-y-0 left-0 w-[3px]", FILL[props.severity(row.original)])}
                      />
                    )}
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function HeaderCell({
  meta,
  sort,
  children,
}: {
  meta: { width?: string; align?: "right"; from?: "lg" | "xl"; sort?: string } | undefined;
  sort?: Sort;
  children: ReactNode;
}) {
  const key = meta?.sort;
  const sorted = key !== undefined && sort?.key === key;
  const Arrow = sort?.order === "asc" ? ArrowUp : ArrowDown;
  return (
    <th
      scope="col"
      style={{ width: meta?.width }}
      aria-sort={sorted ? (sort.order === "asc" ? "ascending" : "descending") : undefined}
      className={cx(
        "th sticky top-0 z-10 h-8 truncate border-b bg-surface px-2 text-left first:pl-4 last:pr-4",
        meta?.align === "right" && "text-right",
        meta?.from && FROM[meta.from],
      )}
    >
      {key && sort ? (
        <button
          type="button"
          className={cx("inline-flex items-center gap-1 rounded hover:text-ink", sorted && "text-ink")}
          onClick={() => {
            sort.onChange(key, sorted && sort.order === "desc" ? "asc" : "desc");
          }}
        >
          {children}
          {sorted && <Arrow size={11} />}
        </button>
      ) : (
        children
      )}
    </th>
  );
}

function isControl(e: MouseEvent): boolean {
  return (
    Boolean((e.target as HTMLElement).closest("a, button, input, select")) || Boolean(window.getSelection()?.toString())
  );
}
