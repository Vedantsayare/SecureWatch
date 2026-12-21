export type Role = "admin" | "analyst";
export const SEVERITIES = ["critical", "high", "medium", "low"] as const;
export type Severity = (typeof SEVERITIES)[number];
export const ALERT_STATUSES = ["open", "investigating", "resolved", "false_positive"] as const;
export type AlertStatus = (typeof ALERT_STATUSES)[number];
export const INCIDENT_STATUSES = ["open", "investigating", "resolved"] as const;
export type IncidentStatus = (typeof INCIDENT_STATUSES)[number];
export type Stage = "recon" | "access" | "compromise" | "impact";
export type TriageStatus = "new" | "reviewed" | "dismissed";
export const EVENT_TYPES = [
  "login_failed",
  "login_success",
  "unauthorized_access",
  "forbidden_access",
  "not_found_enum",
  "sql_injection_attempt",
  "xss_attempt",
  "path_traversal_attempt",
  "rate_limit_exceeded",
  "privilege_change",
  "suspicious_file_access",
  "mfa_failed",
  "password_reset_request",
  "port_scan",
] as const;
export type EventType = (typeof EVENT_TYPES)[number];

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Me {
  id: string;
  username: string;
  email: string;
  full_name: string;
  role: Role;
  mfa_enabled: boolean;
  mfa_setup_required: boolean;
  last_login_at: string | null;
}

export interface UserRef {
  id: string;
  username: string;
  full_name: string;
}

export interface EventRow {
  id: number;
  occurred_at: string;
  received_at: string;
  source_ip: string;
  event_type: EventType;
  description: string;
  severity: Severity;
  username: string | null;
  endpoint: string | null;
  http_method: string | null;
  status_code: number | null;
  country_code: string | null;
  sensor_id: string | null;
  triage_status: TriageStatus;
}

export interface EventDetail extends EventRow {
  user_agent: string | null;
  analyst_notes: string | null;
  raw: Record<string, unknown> | null;
  updated_at: string;
  sensor_name: string | null;
  alerts: { id: string; title: string; severity: Severity; status: AlertStatus }[];
}

export interface Alert {
  id: string;
  rule_key: string;
  title: string;
  description: string;
  severity: Severity;
  status: AlertStatus;
  source_ip: string | null;
  username: string | null;
  first_seen: string;
  last_seen: string;
  event_count: number;
  assigned_to: string | null;
  assignee: UserRef | null;
  mitre_technique: string | null;
  incident_id: string | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
  resolution_reason: string | null;
}

export interface AlertPage extends Page<Alert> {
  counts: Record<AlertStatus, number>;
}

export interface TimelineEntry {
  at: string;
  kind: "raised" | "status" | "assigned" | "note" | "delivery" | "alert" | "changed";
  actor: string | null;
  text: string;
  body: string | null;
  outcome: "success" | "failure" | null;
  severity: Severity | null;
  alert_id: string | null;
}

export interface AlertDetail extends Alert {
  rule_title: string;
  stage: Stage | null;
  ip_risk: number | null;
  ip_country: string | null;
  ip_watchlisted: boolean;
  incident_title: string | null;
  evidence: EventRow[];
  evidence_total: number;
  timeline: TimelineEntry[];
}

export interface RelatedAlert {
  id: string;
  rule_key: string;
  title: string;
  severity: Severity;
  status: AlertStatus;
  first_seen: string;
  last_seen: string;
}

export interface Incident {
  id: string;
  title: string;
  severity: Severity;
  status: IncidentStatus;
  primary_ip: string | null;
  first_seen: string;
  last_seen: string;
  stage: Stage;
  summary: string;
  assigned_to: string | null;
  assignee: UserRef | null;
  alert_count: number;
}

export interface IncidentPage extends Page<Incident> {
  counts: Record<IncidentStatus, number>;
}

export interface IncidentDetail extends Incident {
  alerts: RelatedAlert[];
  timeline: TimelineEntry[];
  usernames: string[];
  endpoints: string[];
  addresses: string[];
  event_count: number;
}

export interface IpRow {
  ip: string;
  risk_score: number;
  first_seen: string | null;
  last_seen: string | null;
  event_count: number;
  alert_count: number;
  country_code: string | null;
  asn: number | null;
  watchlisted: boolean;
  blocked: boolean;
  watch_reason: string | null;
  watch_expires_at: string | null;
}

export interface IpDetail extends IpRow {
  notes: string | null;
  events_24h: number;
  event_types: Partial<Record<EventType, number>>;
  usernames: string[];
  timeline: { at: string; count: number }[];
  alerts: RelatedAlert[];
  incidents: Incident[];
}

export interface Figure {
  value: number | null;
  previous: number | null;
}

export interface Summary {
  events_24h: Figure;
  events_total: number;
  open_alerts: Figure;
  urgent_open: Figure;
  mttr_minutes: Figure;
  alerts_by_severity: Record<Severity, number>;
  alerts_by_status: Record<AlertStatus, number>;
  last_resolved_at: string | null;
  detector_ok: boolean;
}

export interface TimelineBucket extends Record<Severity, number> {
  at: string;
}

export interface Timeline {
  hours: number;
  bucket_minutes: number;
  buckets: TimelineBucket[];
}

export interface RuleField {
  name: string;
  label: string;
  kind: "count" | "minutes" | "days" | "number" | "paths";
  minimum: number;
  maximum: number;
  default: number | string[];
  help: string;
}

export interface Rule {
  id: string;
  key: string;
  title: string;
  description: string;
  enabled: boolean;
  severity_default: Severity;
  params: Record<string, number | string[]>;
  fields: RuleField[];
  mitre_technique: string | null;
  kill_chain_stage: Stage;
  updated_at: string;
  updated_by: string | null;
  last_triggered: string | null;
  alerts_7d: number;
}

export interface Backtest {
  days: number;
  events_checked: number;
  truncated: boolean;
  total: number;
  alerts: {
    title: string;
    description: string;
    severity: Severity;
    source_ip: string | null;
    username: string | null;
    first_seen: string;
    last_seen: string;
    event_count: number;
  }[];
}

export type SensorKind = "app" | "logtail" | "simulator" | "manual";

export interface Sensor {
  id: string;
  name: string;
  kind: SensorKind;
  key_prefix: string;
  last_seen_at: string | null;
  is_active: boolean;
  created_at: string;
  events_per_minute: number;
  events_24h: number;
}

export interface AuditEntry {
  id: number;
  occurred_at: string;
  actor_id: string | null;
  actor_username: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  source_ip: string | null;
  user_agent: string | null;
  outcome: "success" | "failure";
  details: Record<string, unknown> | null;
}

export interface User extends UserRef {
  email: string;
  role: Role;
  is_active: boolean;
  mfa_enabled: boolean;
  locked_until: string | null;
  failed_login_count: number;
  last_login_at: string | null;
  created_at: string;
}

export interface Channel {
  id: string;
  kind: "email" | "webhook";
  name: string;
  target: string;
  format: "securewatch" | "slack" | "teams" | "discord";
  enabled: boolean;
  has_secret: boolean;
}

export interface NotifyRoute {
  id: string;
  channel_id: string;
  min_severity: Severity;
  rule_keys: string[] | null;
}

export interface Delivery {
  id: number;
  alert_id: string | null;
  alert_title: string | null;
  channel_id: string;
  channel_name: string;
  status: "sent" | "failed";
  attempt: number;
  error: string | null;
  sent_at: string;
}

export interface AppSettings {
  business_hours: { timezone: string; start: string; end: string; days: number[] };
  retention_days: number;
  blocklist_url: string;
  blocklist_configured: boolean;
  require_admin_mfa: boolean;
  mail_configured: boolean;
}

export interface SessionRow {
  id: string;
  user_agent: string;
  ip: string | null;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  current: boolean;
}

export interface SavedView {
  id: string;
  page: string;
  name: string;
  query: Record<string, string>;
}
