import type { AlertStatus, EventType, SensorKind, Severity, Stage, TriageStatus } from "./types";

const MINUTE = 60;
const HOUR = 3600;
const DAY = 86400;

/** "3 min ago"; for anything older than a month, the date. */
export function relative(iso: string, now = Date.now()): string {
  const seconds = Math.round((now - Date.parse(iso)) / 1000);
  if (seconds < -5) return until(iso, now);
  if (seconds < 5) return "just now";
  if (seconds < MINUTE) return `${seconds} s ago`;
  if (seconds < HOUR) return `${Math.floor(seconds / MINUTE)} min ago`;
  if (seconds < DAY) return `${Math.floor(seconds / HOUR)} h ago`;
  if (seconds < 30 * DAY) return `${Math.floor(seconds / DAY)} d ago`;
  return iso.slice(0, 10);
}

function until(iso: string, now: number): string {
  return `in ${duration((Date.parse(iso) - now) / 60000)}`;
}

const pad = (n: number) => String(n).padStart(2, "0");

/** Local time as 2025-01-31 09:30:05, the way a logbook writes it. */
export function absolute(iso: string): string {
  const d = new Date(iso);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${clock(iso)}`;
}

export function clock(iso: string): string {
  const d = new Date(iso);
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

export function zone(iso: string): string {
  const minutes = -new Date(iso).getTimezoneOffset();
  const sign = minutes < 0 ? "-" : "+";
  return `UTC${sign}${pad(Math.floor(Math.abs(minutes) / 60))}:${pad(Math.abs(minutes) % 60)}`;
}

export function duration(minutes: number): string {
  if (minutes < 1) return "under 1 min";
  if (minutes < 60) return `${Math.round(minutes)} min`;
  if (minutes < 48 * 60) {
    const h = Math.floor(minutes / 60);
    const m = Math.round(minutes % 60);
    return m && h < 10 ? `${h} h ${m} min` : `${h} h`;
  }
  return `${Math.round(minutes / 1440)} d`;
}

const grouped = new Intl.NumberFormat("en-US");
export const number = (n: number) => grouped.format(n);

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${number(n)} ${n === 1 ? one : many}`;
}

export const severityLabel: Record<Severity, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
};
export const statusLabel: Record<AlertStatus, string> = {
  open: "Open",
  investigating: "Investigating",
  resolved: "Resolved",
  false_positive: "False positive",
};
export const stageLabel: Record<Stage, string> = {
  recon: "Recon",
  access: "Access",
  compromise: "Compromise",
  impact: "Impact",
};
export const triageLabel: Record<TriageStatus, string> = {
  new: "New",
  reviewed: "Reviewed",
  dismissed: "Dismissed",
};
export const typeLabel: Record<EventType, string> = {
  login_failed: "Failed login",
  login_success: "Login",
  unauthorized_access: "Unauthorized",
  forbidden_access: "Forbidden",
  not_found_enum: "Not found",
  sql_injection_attempt: "SQL injection",
  xss_attempt: "Script injection",
  path_traversal_attempt: "Path traversal",
  rate_limit_exceeded: "Rate limited",
  privilege_change: "Privilege change",
  suspicious_file_access: "File access",
  mfa_failed: "Failed code",
  password_reset_request: "Password reset",
  port_scan: "Port scan",
};
export const kindLabel: Record<SensorKind, string> = {
  app: "Application",
  logtail: "Log agent",
  simulator: "Simulator",
  manual: "Script",
};
export const ruleLabel: Record<string, string> = {
  brute_force: "Brute force",
  protected_endpoint_probing: "Endpoint probing",
  credential_stuffing: "Credential stuffing",
  distributed_brute_force: "Distributed brute force",
  success_after_failures: "Login after failures",
  injection_signatures: "Injection attempt",
  endpoint_enumeration: "Enumeration",
  privilege_escalation_chain: "Privilege change",
  off_hours_admin: "Off-hours admin",
  volume_anomaly: "Unusual volume",
  watchlist_hit: "Watched address",
};

/** Values are ISO strings, or "24h" style for a range that moves with the clock. */
export function resolveFrom(value: string): string {
  const match = /^(\d{1,4})h$/.exec(value);
  return match ? new Date(Date.now() - Number(match[1]) * 3_600_000).toISOString() : value;
}
