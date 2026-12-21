import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router-dom";

export type FilterValues = Record<string, string | string[]>;

/** Which filters a page has; an array default marks a filter that takes several values. */
export function readFilters<T extends FilterValues>(params: URLSearchParams, defaults: T): T {
  const out: FilterValues = {};
  for (const [key, fallback] of Object.entries(defaults)) {
    out[key] = Array.isArray(fallback)
      ? params.has(key)
        ? params.getAll(key).filter(Boolean)
        : fallback
      : (params.get(key) ?? fallback);
  }
  return out as T;
}

/** Only differences from the defaults end up in the address, which keeps links short. */
export function writeFilters<T extends FilterValues>(values: T, defaults: T): URLSearchParams {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    const fallback = defaults[key];
    if (Array.isArray(value)) {
      if (value.join("\n") === (Array.isArray(fallback) ? fallback.join("\n") : "")) continue;
      if (value.length === 0) params.append(key, "");
      for (const item of value) params.append(key, item);
    } else if (value !== fallback) {
      params.set(key, value);
    }
  }
  return params;
}

/** Filters live in the address bar: shareable, bookmarkable, and the back button works. */
export function useFilters<T extends FilterValues>(defaults: T) {
  const [params, setParams] = useSearchParams();
  const values = useMemo(() => readFilters(params, defaults), [params, defaults]);
  const set = useCallback(
    (patch: Partial<T>) => {
      setParams(
        (current) => {
          const now = readFilters(current, defaults);
          // A new filter always starts at the first page.
          const page = "page" in defaults && !("page" in patch) ? { page: defaults.page } : {};
          return writeFilters({ ...now, ...page, ...patch } as T, defaults);
        },
        { replace: true },
      );
    },
    [setParams, defaults],
  );
  const reset = useCallback(() => {
    setParams({}, { replace: true });
  }, [setParams]);
  const active = Object.keys(defaults).some(
    (k) => !["page", "sort", "order"].includes(k) && String(values[k]) !== String(defaults[k]),
  );
  return { values, set, reset, active, defaults };
}
