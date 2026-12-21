import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "./api";
import { resolveFrom } from "./format";
import type {
  Alert,
  AlertDetail,
  AlertPage,
  AlertStatus,
  EventDetail,
  EventRow,
  Incident,
  IncidentDetail,
  IncidentPage,
  IpDetail,
  IpRow,
  Page,
  SavedView,
  Summary,
  Timeline,
  UserRef,
} from "./types";

type Filters = Record<string, string | string[]>;

export const useSummary = () =>
  useQuery({ queryKey: ["dashboard", "summary"], queryFn: () => api.get<Summary>("/dashboard/summary") });

export const useTimeline = (hours: number) =>
  useQuery({
    queryKey: ["dashboard", "timeline", hours],
    queryFn: () => api.get<Timeline>("/dashboard/timeline", { hours }),
    placeholderData: keepPreviousData,
  });

export const useTopSources = () =>
  useQuery({ queryKey: ["dashboard", "sources"], queryFn: () => api.get<IpRow[]>("/dashboard/top-sources", { limit: 5 }) });

export const useAttention = () =>
  useQuery({
    queryKey: ["dashboard", "attention"],
    queryFn: () => api.get<{ alerts: Alert[]; alerts_total: number; addresses: IpRow[] }>("/dashboard/attention"),
  });

export const useActivity = () =>
  useQuery({
    queryKey: ["dashboard", "activity"],
    queryFn: () => api.get<{ alerts: Alert[]; events: EventRow[] }>("/dashboard/activity"),
  });

export const useEvents = (filters: Filters) =>
  useQuery({
    queryKey: ["events", filters],
    // "24h" stays in the key and becomes a moment in time only when we ask the server.
    queryFn: () => api.get<Page<EventRow>>("/events", { ...filters, from: resolveFrom(String(filters.from ?? "")) }),
    placeholderData: keepPreviousData,
  });

export const useEvent = (id: string) =>
  useQuery({ queryKey: ["event", id], queryFn: () => api.get<EventDetail>(`/events/${id}`) });

export const useAlerts = (filters: Filters) =>
  useQuery({
    queryKey: ["alerts", filters],
    queryFn: () => api.get<AlertPage>("/alerts", filters),
    placeholderData: keepPreviousData,
  });

export const useAlert = (id: string) =>
  useQuery({ queryKey: ["alert", id], queryFn: () => api.get<AlertDetail>(`/alerts/${id}`) });

export const useIncidents = (filters: Filters) =>
  useQuery({
    queryKey: ["incidents", filters],
    queryFn: () => api.get<IncidentPage>("/incidents", filters),
    placeholderData: keepPreviousData,
  });

export const useIncident = (id: string) =>
  useQuery({ queryKey: ["incident", id], queryFn: () => api.get<IncidentDetail>(`/incidents/${id}`) });

export const useIp = (ip: string) =>
  useQuery({ queryKey: ["ip", ip], queryFn: () => api.get<IpDetail>(`/ips/${encodeURIComponent(ip)}`) });

export const usePeople = () =>
  useQuery({ queryKey: ["people"], queryFn: () => api.get<UserRef[]>("/people"), staleTime: 300_000 });

export const useViews = () => useQuery({ queryKey: ["views"], queryFn: () => api.get<SavedView[]>("/views") });

/** A mutation that marks the named query groups as stale when it succeeds. */
export function useAction<V, R>(run: (input: V) => Promise<R>, stale: string[]) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => Promise.all(stale.map((key) => client.invalidateQueries({ queryKey: [key] }))),
  });
}

const ALERT_GROUPS = ["alerts", "alert", "dashboard", "incident", "incidents", "ip"];

export const useAssign = () =>
  useAction(
    ({ id, userId }: { id: string; userId: string | null }) =>
      api.patch<Alert>(`/alerts/${id}/assign`, { user_id: userId }),
    ALERT_GROUPS,
  );

export const useSetStatus = () =>
  useAction(
    ({ id, status, reason }: { id: string; status: AlertStatus; reason?: string }) =>
      api.patch<Alert>(`/alerts/${id}/status`, { status, reason: reason ?? null }),
    ALERT_GROUPS,
  );

export const useAddNote = () =>
  useAction(({ id, body }: { id: string; body: string }) => api.post(`/alerts/${id}/notes`, { body }), ["alert"]);

export const usePatchIncident = () =>
  useAction(
    ({ id, ...patch }: { id: string } & Partial<Pick<Incident, "title" | "status" | "stage" | "assigned_to">>) =>
      api.patch<Incident>(`/incidents/${id}`, patch),
    ["incident", "incidents"],
  );
