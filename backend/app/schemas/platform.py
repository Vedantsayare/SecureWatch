"""Schemas for addresses, rules, notifications, settings, views and the dashboard."""

from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID
from zoneinfo import available_timezones

from pydantic import (
    EmailStr,
    Field,
    StringConstraints,
    TypeAdapter,
    field_validator,
    model_validator,
)

from app.db.models.enums import (
    AlertStatus,
    ChannelKind,
    DeliveryStatus,
    Severity,
    Stage,
    WebhookFormat,
)
from app.schemas.alerts import AlertOut, IncidentOut, RelatedAlert
from app.schemas.common import AwareDatetime, IpStr, NoteText, Out, ReasonText, ShortText, Strict
from app.schemas.events import EventOut

# --- Addresses ------------------------------------------------------------------


class IpOut(Out):
    ip: str
    risk_score: int
    first_seen: datetime | None
    last_seen: datetime | None
    event_count: int
    alert_count: int
    country_code: str | None
    asn: int | None
    watchlisted: bool
    blocked: bool
    watch_reason: str | None
    watch_expires_at: datetime | None


class IpBucket(Out):
    at: datetime
    count: int


class IpDetail(IpOut):
    notes: str | None
    events_24h: int
    event_types: dict[str, int]
    usernames: list[str]
    timeline: list[IpBucket]
    alerts: list[RelatedAlert]
    incidents: list[IncidentOut]


class IpUpdate(Strict):
    notes: NoteText | Literal[""]


class WatchIn(Strict):
    ip: IpStr
    reason: ReasonText
    expires_at: AwareDatetime | None = None
    blocked: bool = Field(default=False, description="Also publish in blocklist.txt")


# --- Rules ------------------------------------------------------------------------


class ParamOut(Out):
    name: str
    label: str
    kind: str
    minimum: float
    maximum: float
    default: Any
    help: str


class RuleOut(Out):
    id: UUID
    key: str
    title: str
    description: str
    enabled: bool
    severity_default: Severity
    params: dict[str, Any]
    fields: list[ParamOut]
    mitre_technique: str | None
    kill_chain_stage: Stage
    updated_at: datetime
    updated_by: str | None
    last_triggered: datetime | None
    alerts_7d: int


class RuleUpdate(Strict):
    enabled: bool | None = None
    params: dict[str, Any] | None = None


class BacktestIn(Strict):
    params: dict[str, Any] = {}
    days: Annotated[int, Field(ge=1, le=30)] = 7


class BacktestAlert(Out):
    title: str
    description: str
    severity: Severity
    source_ip: str | None
    username: str | None
    first_seen: datetime
    last_seen: datetime
    event_count: int


class BacktestOut(Out):
    days: int
    events_checked: int
    truncated: bool
    total: int
    alerts: list[BacktestAlert]


# --- Notifications ------------------------------------------------------------------

WebhookSecret = Annotated[str, StringConstraints(min_length=16, max_length=200)]


class ChannelIn(Strict):
    kind: ChannelKind
    name: ShortText
    target: Annotated[str, StringConstraints(min_length=3, max_length=500)]
    format: WebhookFormat = WebhookFormat.securewatch
    secret: WebhookSecret | None = None
    enabled: bool = True

    @model_validator(mode="after")
    def _target_fits_kind(self) -> Self:
        check_target(self.kind, self.target)
        return self


def check_target(kind: str, target: str) -> None:
    if kind == ChannelKind.email:
        try:
            TypeAdapter(EmailStr).validate_python(target)
        except ValueError as exc:
            raise ValueError("Enter a valid e-mail address.") from exc
    elif not target.startswith(("https://", "http://")):
        raise ValueError("The webhook address must start with https://.")


class ChannelUpdate(Strict):
    name: ShortText | None = None
    target: Annotated[str, StringConstraints(min_length=3, max_length=500)] | None = None
    format: WebhookFormat | None = None
    secret: WebhookSecret | None = None
    enabled: bool | None = None


class ChannelOut(Out):
    id: UUID
    kind: ChannelKind
    name: str
    target: str
    format: WebhookFormat
    enabled: bool
    has_secret: bool


class NotifyRuleIn(Strict):
    channel_id: UUID
    min_severity: Severity
    rule_keys: Annotated[list[str], Field(max_length=30)] | None = None


class NotifyRuleOut(Out):
    id: UUID
    channel_id: UUID
    min_severity: Severity
    rule_keys: list[str] | None


class DeliveryOut(Out):
    id: int
    alert_id: UUID | None
    alert_title: str | None
    channel_id: UUID
    channel_name: str
    status: DeliveryStatus
    attempt: int
    error: str | None
    sent_at: datetime


# --- Settings and views ---------------------------------------------------------------

Clock = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class BusinessHours(Strict):
    timezone: str
    start: Clock
    end: Clock
    days: Annotated[list[Annotated[int, Field(ge=1, le=7)]], Field(min_length=1, max_length=7)]

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        if value not in available_timezones():
            raise ValueError("Unknown time zone.")
        return value

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.start >= self.end:
            raise ValueError("The day must end after it starts.")
        self.days = sorted(set(self.days))
        return self


class SettingsOut(Out):
    business_hours: BusinessHours
    retention_days: int
    blocklist_url: str
    blocklist_configured: bool
    require_admin_mfa: bool
    mail_configured: bool


class SettingsUpdate(Strict):
    business_hours: BusinessHours | None = None
    retention_days: Annotated[int, Field(ge=7, le=730)] | None = None


class ViewIn(Strict):
    page: Literal["events", "alerts"]
    name: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    query: dict[
        Annotated[str, StringConstraints(max_length=40)],
        Annotated[str, StringConstraints(max_length=300)],
    ]


class ViewOut(Out):
    id: UUID
    page: str
    name: str
    query: dict[str, str]


# --- Dashboard --------------------------------------------------------------------------


class Figure(Out):
    value: float | None
    previous: float | None


class SummaryOut(Out):
    events_24h: Figure
    events_total: int
    open_alerts: Figure
    urgent_open: Figure
    mttr_minutes: Figure
    alerts_by_severity: dict[Severity, int]
    alerts_by_status: dict[AlertStatus, int]
    last_resolved_at: datetime | None
    detector_ok: bool


class TimelineBucket(Out):
    at: datetime
    low: int = 0
    medium: int = 0
    high: int = 0
    critical: int = 0


class TimelineOut(Out):
    hours: int
    bucket_minutes: int
    buckets: list[TimelineBucket]


class AttentionOut(Out):
    alerts: list[AlertOut]
    alerts_total: int
    addresses: list[IpOut]


class ActivityOut(Out):
    alerts: list[AlertOut]
    events: list[EventOut]
