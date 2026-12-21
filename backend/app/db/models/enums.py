"""Closed vocabularies used across the database, the API and the detector."""

from enum import StrEnum


class Role(StrEnum):
    admin = "admin"
    analyst = "analyst"


class Severity(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"

    @property
    def rank(self) -> int:
        return SEVERITY_ORDER.index(self)


SEVERITY_ORDER = [Severity.low, Severity.medium, Severity.high, Severity.critical]


class EventType(StrEnum):
    login_failed = "login_failed"
    login_success = "login_success"
    unauthorized_access = "unauthorized_access"
    forbidden_access = "forbidden_access"
    not_found_enum = "not_found_enum"
    sql_injection_attempt = "sql_injection_attempt"
    xss_attempt = "xss_attempt"
    path_traversal_attempt = "path_traversal_attempt"
    rate_limit_exceeded = "rate_limit_exceeded"
    privilege_change = "privilege_change"
    suspicious_file_access = "suspicious_file_access"
    mfa_failed = "mfa_failed"
    password_reset_request = "password_reset_request"  # noqa: S105
    port_scan = "port_scan"


class TriageStatus(StrEnum):
    new = "new"
    reviewed = "reviewed"
    dismissed = "dismissed"


class AlertStatus(StrEnum):
    open = "open"
    investigating = "investigating"
    resolved = "resolved"
    false_positive = "false_positive"


ACTIVE_ALERT_STATUSES = (AlertStatus.open, AlertStatus.investigating)


class IncidentStatus(StrEnum):
    open = "open"
    investigating = "investigating"
    resolved = "resolved"


class Stage(StrEnum):
    recon = "recon"
    access = "access"
    compromise = "compromise"
    impact = "impact"

    @property
    def rank(self) -> int:
        return list(Stage).index(self)


class SensorKind(StrEnum):
    app = "app"
    logtail = "logtail"
    simulator = "simulator"
    manual = "manual"


class ChannelKind(StrEnum):
    email = "email"
    webhook = "webhook"


class WebhookFormat(StrEnum):
    securewatch = "securewatch"
    slack = "slack"
    teams = "teams"
    discord = "discord"


class DeliveryStatus(StrEnum):
    sent = "sent"
    failed = "failed"
