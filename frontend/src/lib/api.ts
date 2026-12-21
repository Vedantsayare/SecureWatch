/** Same-origin JSON client: CSRF header, one silent refresh, typed errors. */

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly fields: { field: string; message: string }[] = [],
    readonly requestId?: string,
  ) {
    super(message);
  }
}

const BASE = "/api/v1";
let refreshing: Promise<boolean> | null = null;
let onSessionEnd: () => void = () => undefined;

/** Called once when the server no longer accepts our session. */
export function setSessionEndHandler(handler: () => void) {
  onSessionEnd = handler;
}

export function endSession() {
  onSessionEnd();
}

function csrf(): string {
  return /(?:^|;\s*)sw_csrf=([^;]+)/.exec(document.cookie)?.[1] ?? "";
}

/** Parallel callers share one refresh. */
export function refreshSession(): Promise<boolean> {
  refreshing ??= fetch(`${BASE}/auth/refresh`, {
    method: "POST",
    headers: { "X-CSRF-Token": csrf() },
  })
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

async function toError(response: Response): Promise<ApiError> {
  try {
    const { error } = (await response.json()) as {
      error: { code: string; message: string; request_id?: string; fields?: { field: string; message: string }[] };
    };
    return new ApiError(response.status, error.code, error.message, error.fields, error.request_id);
  } catch {
    return new ApiError(response.status, "unknown", "The server gave an answer we did not expect.");
  }
}

type Query = Record<string, string | number | boolean | string[] | null | undefined>;

export function queryString(query?: Query): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value === undefined || value === null || value === "") continue;
    for (const item of Array.isArray(value) ? value : [value]) params.append(key, String(item));
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

export function apiUrl(path: string, query?: Query): string {
  return `${BASE}${path}${queryString(query)}`;
}

/** Endpoints where 401 is an answer about the form, not about the session. */
const PUBLIC = ["/auth/login", "/auth/mfa"];

async function request<T>(method: string, path: string, query?: Query, body?: unknown): Promise<T> {
  const send = () =>
    fetch(apiUrl(path, query), {
      method,
      headers: {
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
        ...(method === "GET" ? {} : { "X-CSRF-Token": csrf() }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  let response: Response;
  try {
    response = await send();
    if (response.status === 401 && !PUBLIC.includes(path)) {
      if (await refreshSession()) response = await send();
      if (response.status === 401) endSession();
    }
  } catch {
    throw new ApiError(0, "offline", "SecureWatch cannot be reached. Check your connection.");
  }
  if (!response.ok) throw await toError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  get: <T>(path: string, query?: Query) => request<T>("GET", path, query),
  post: <T>(path: string, body: unknown = {}) => request<T>("POST", path, undefined, body),
  patch: <T>(path: string, body: unknown) => request<T>("PATCH", path, undefined, body),
  delete: (path: string) => request<undefined>("DELETE", path),
};

export function messageOf(error: unknown): string {
  if (error instanceof ApiError) {
    const [first] = error.fields;
    return first ? first.message : error.message;
  }
  return "Something went wrong. Try again.";
}
