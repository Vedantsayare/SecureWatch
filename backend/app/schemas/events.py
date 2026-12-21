"""Event, ingest and sensor schemas."""

import json
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AfterValidator, Field, StringConstraints

from app.db.models.enums import EventType, SensorKind, Severity, TriageStatus
from app.schemas.common import AwareDatetime, IpStr, NoteText, Out, ShortText, Strict

MAX_RAW_BYTES = 8 * 1024


def _no_control(value: str) -> str:
    if "\x00" in value:
        raise ValueError("must not contain NUL characters")
    return value


def _small_raw(value: dict[str, Any]) -> dict[str, Any]:
    encoded = json.dumps(value)
    if len(encoded) > MAX_RAW_BYTES:
        raise ValueError(f"must be at most {MAX_RAW_BYTES} bytes")
    if "\\u0000" in encoded:
        raise ValueError("must not contain NUL characters")
    return value


type ShortCode = Annotated[str, StringConstraints(max_length=10), AfterValidator(_no_control)]
type Text128 = Annotated[str, StringConstraints(max_length=128), AfterValidator(_no_control)]
type ShortCode0 = Annotated[str, StringConstraints(max_length=400), AfterValidator(_no_control)]
type Text1000 = Annotated[str, StringConstraints(max_length=1000), AfterValidator(_no_control)]
type Description = Annotated[
    str, StringConstraints(min_length=1, max_length=1000), AfterValidator(_no_control)
]


class EventIn(Strict):
    """One event as sent by a sensor."""

    occurred_at: AwareDatetime
    source_ip: IpStr
    event_type: EventType
    description: Description
    severity: Severity | None = Field(default=None, description="Defaults by event type")
    username: Text128 | None = None
    endpoint: Text1000 | None = None
    http_method: ShortCode | None = None
    status_code: Annotated[int, Field(ge=100, le=599)] | None = None
    user_agent: ShortCode0 | None = None
    raw: Annotated[dict[str, Any], AfterValidator(_small_raw)] | None = None


class IngestIn(Strict):
    events: Annotated[list[EventIn], Field(min_length=1, max_length=500)]


class IngestOut(Out):
    accepted: int
    first_id: int
    last_id: int


class EventOut(Out):
    id: int
    occurred_at: datetime
    received_at: datetime
    source_ip: str
    event_type: EventType
    description: str
    severity: Severity
    username: str | None
    endpoint: str | None
    http_method: str | None
    status_code: int | None
    country_code: str | None
    sensor_id: UUID | None
    triage_status: TriageStatus


class LinkedAlert(Out):
    id: UUID
    title: str
    severity: Severity
    status: str


class EventDetail(EventOut):
    user_agent: str | None
    analyst_notes: str | None
    raw: dict[str, Any] | None
    updated_at: datetime
    sensor_name: str | None = None
    alerts: list[LinkedAlert] = []


class EventUpdate(Strict):
    severity: Severity | None = None
    triage_status: TriageStatus | None = None
    analyst_notes: NoteText | Literal[""] | None = None


class SensorCreate(Strict):
    name: ShortText
    kind: SensorKind


class SensorOut(Out):
    id: UUID
    name: str
    kind: SensorKind
    key_prefix: str
    last_seen_at: datetime | None
    is_active: bool
    created_at: datetime
    events_per_minute: float = 0
    events_24h: int = 0


class SensorCreated(SensorOut):
    api_key: str = Field(description="Shown once. Only its hash is stored.")
