"""Alert and incident schemas."""

from datetime import datetime
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import model_validator

from app.db.models.enums import AlertStatus, IncidentStatus, Severity, Stage
from app.schemas.common import NoteText, Out, ReasonText, ShortText, Strict, UserRef
from app.schemas.events import EventOut


class AlertOut(Out):
    id: UUID
    rule_key: str
    title: str
    description: str
    severity: Severity
    status: AlertStatus
    source_ip: str | None
    username: str | None
    first_seen: datetime
    last_seen: datetime
    event_count: int
    assigned_to: UUID | None
    assignee: UserRef | None = None
    mitre_technique: str | None
    incident_id: UUID | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    resolution_reason: str | None


class TimelineEntry(Out):
    """One line in the history of an alert or incident."""

    at: datetime
    kind: Literal["raised", "status", "assigned", "note", "delivery", "alert", "changed"]
    actor: str | None = None
    text: str
    body: str | None = None
    outcome: Literal["success", "failure"] | None = None
    severity: Severity | None = None
    alert_id: UUID | None = None


class RelatedAlert(Out):
    id: UUID
    rule_key: str
    title: str
    severity: Severity
    status: AlertStatus
    first_seen: datetime
    last_seen: datetime


class AlertDetail(AlertOut):
    rule_title: str
    stage: Stage | None
    ip_risk: int | None
    ip_country: str | None
    ip_watchlisted: bool
    incident_title: str | None
    evidence: list[EventOut]
    evidence_total: int
    timeline: list[TimelineEntry]


class StatusIn(Strict):
    status: AlertStatus
    reason: ReasonText | None = None

    @model_validator(mode="after")
    def _needs_reason(self) -> Self:
        closing = self.status in (AlertStatus.resolved, AlertStatus.false_positive)
        if closing and not self.reason:
            raise ValueError("Give a reason when you close an alert.")
        return self


class AssignIn(Strict):
    user_id: UUID | None


class NoteIn(Strict):
    body: NoteText


class NoteOut(Out):
    id: UUID
    body: str
    created_at: datetime
    author: UserRef | None


class IncidentOut(Out):
    id: UUID
    title: str
    severity: Severity
    status: IncidentStatus
    primary_ip: str | None
    first_seen: datetime
    last_seen: datetime
    stage: Stage
    summary: str
    assigned_to: UUID | None
    assignee: UserRef | None = None
    alert_count: int = 0
    created_at: datetime
    updated_at: datetime


class IncidentDetail(IncidentOut):
    alerts: list[RelatedAlert]
    timeline: list[TimelineEntry]
    usernames: list[str]
    endpoints: list[str]
    addresses: list[str]
    event_count: int


class IncidentUpdate(Strict):
    title: ShortText | None = None
    status: IncidentStatus | None = None
    severity: Severity | None = None
    stage: Stage | None = None
    assigned_to: UUID | None = None


def pushed(model: Out) -> dict[str, Any]:
    """JSON form used in live messages."""
    return model.model_dump(mode="json")
