"""Read and work on alerts."""

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import ColumnElement, Select, case, func, or_, select
from sqlalchemy.dialects.postgresql import TEXT
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.deps import Actor
from app.core.errors import AppError, not_found
from app.db.base import utcnow
from app.db.models import (
    Alert,
    AlertEvent,
    AlertNote,
    AuditLog,
    Event,
    Incident,
    IpIntel,
    NotificationChannel,
    NotificationDelivery,
    User,
)
from app.db.models.enums import ACTIVE_ALERT_STATUSES, SEVERITY_ORDER, AlertStatus, Severity
from app.db.session import publish
from app.detector import scoring
from app.detector.rules import RULES
from app.schemas.alerts import AlertDetail, AlertOut, TimelineEntry, pushed
from app.schemas.events import EventOut
from app.services import audit

EVIDENCE_SHOWN = 100

severity_rank = case({s.value: i for i, s in enumerate(SEVERITY_ORDER)}, value=Alert.severity)
SORTS: dict[str, Any] = {
    "last_seen": Alert.last_seen,
    "first_seen": Alert.first_seen,
    "created_at": Alert.created_at,
    "severity": severity_rank,
    "event_count": Alert.event_count,
    "source_ip": Alert.source_ip,
    "rule_key": Alert.rule_key,
}


@dataclass(slots=True)
class AlertFilter:
    q: str | None = None
    status: list[AlertStatus] = field(default_factory=list)
    severity: list[Severity] = field(default_factory=list)
    rule_key: list[str] = field(default_factory=list)
    source_ip: str | None = None
    assigned: str | None = None  # "me", "none" or empty

    def clauses(self, actor: Actor, with_status: bool = True) -> list[ColumnElement[bool]]:
        out: list[ColumnElement[bool]] = []
        if self.q:
            out.append(
                or_(
                    Alert.title.icontains(self.q, autoescape=True),
                    Alert.description.icontains(self.q, autoescape=True),
                    Alert.username.icontains(self.q, autoescape=True),
                    func.host(Alert.source_ip).cast(TEXT).startswith(self.q, autoescape=True),
                )
            )
        if with_status and self.status:
            out.append(Alert.status.in_(self.status))
        if self.severity:
            out.append(Alert.severity.in_(self.severity))
        if self.rule_key:
            out.append(Alert.rule_key.in_(self.rule_key))
        if self.source_ip:
            out.append(Alert.source_ip == self.source_ip)
        if self.assigned == "me":
            out.append(Alert.assigned_to == actor.id)
        elif self.assigned == "none":
            out.append(Alert.assigned_to.is_(None))
        return out


async def search(
    db: AsyncSession,
    actor: Actor,
    flt: AlertFilter,
    *,
    sort: str,
    order: str,
    page: int,
    page_size: int,
) -> tuple[list[Alert], int, dict[str, int]]:
    """Rows, their total, and the count of every status under the other filters."""
    counts = dict.fromkeys(AlertStatus, 0)
    grouped = await db.execute(
        select(Alert.status, func.count())
        .where(*flt.clauses(actor, with_status=False))
        .group_by(Alert.status)
    )
    for status, count in grouped:
        counts[AlertStatus(status)] = count
    column = SORTS[sort]
    ordering = column.desc().nulls_last() if order == "desc" else column.asc().nulls_last()
    query: Select[tuple[Alert]] = (
        select(Alert)
        .where(*flt.clauses(actor))
        .options(joinedload(Alert.assignee))
        .order_by(ordering, Alert.last_seen.desc(), Alert.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    wanted = flt.status or list(AlertStatus)
    total = sum(counts[s] for s in wanted)
    return list(await db.scalars(query)), total, {str(k): v for k, v in counts.items()}


async def load(db: AsyncSession, alert_id: uuid.UUID, lock: bool = False) -> Alert:
    query = select(Alert).options(joinedload(Alert.assignee)).where(Alert.id == alert_id)
    if lock:
        query = query.with_for_update(of=Alert)
    alert = await db.scalar(query)
    if alert is None:
        raise not_found("Alert")
    return alert


STATUS_WORDS = {
    "open": "Reopened",
    "investigating": "Moved to investigating",
    "resolved": "Resolved",
    "false_positive": "Marked as false positive",
}


async def _timeline(db: AsyncSession, alert: Alert) -> list[TimelineEntry]:
    entries = [TimelineEntry(at=alert.created_at, kind="raised", text="Alert raised")]
    history = await db.scalars(
        select(AuditLog).where(
            AuditLog.target_type == "alert",
            AuditLog.target_id == str(alert.id),
            AuditLog.action.in_(("alert.status_change", "alert.assign")),
        )
    )
    for row in history:
        details = row.details or {}
        if row.action == "alert.status_change":
            status = details.get("after", {}).get("status", "")
            entries.append(
                TimelineEntry(
                    at=row.occurred_at,
                    kind="status",
                    actor=row.actor_username,
                    text=STATUS_WORDS.get(status, status),
                    body=details.get("reason"),
                )
            )
        else:
            name = details.get("after", {}).get("assignee")
            text = f"Assigned to {name}" if name else "Assignment removed"
            entries.append(
                TimelineEntry(
                    at=row.occurred_at, kind="assigned", actor=row.actor_username, text=text
                )
            )
    notes = await db.scalars(
        select(AlertNote)
        .options(joinedload(AlertNote.author))
        .where(AlertNote.alert_id == alert.id)
    )
    for note in notes:
        author = note.author.username if note.author else None
        entries.append(
            TimelineEntry(
                at=note.created_at, kind="note", actor=author, text="Note", body=note.body
            )
        )
    deliveries = await db.execute(
        select(NotificationDelivery, NotificationChannel.name)
        .join(NotificationChannel, NotificationChannel.id == NotificationDelivery.channel_id)
        .where(NotificationDelivery.alert_id == alert.id)
    )
    for delivery, channel in deliveries:
        sent = delivery.status == "sent"
        entries.append(
            TimelineEntry(
                at=delivery.sent_at,
                kind="delivery",
                text=f"Notification sent to {channel}"
                if sent
                else f"Notification to {channel} failed (attempt {delivery.attempt})",
                body=delivery.error,
                outcome="success" if sent else "failure",
            )
        )
    return sorted(entries, key=lambda e: e.at)


async def detail(db: AsyncSession, alert_id: uuid.UUID) -> AlertDetail:
    alert = await load(db, alert_id)
    rule = RULES.get(alert.rule_key)
    evidence = await db.scalars(
        select(Event)
        .join(AlertEvent, AlertEvent.event_id == Event.id)
        .where(AlertEvent.alert_id == alert.id)
        .order_by(Event.occurred_at.desc(), Event.id.desc())
        .limit(EVIDENCE_SHOWN)
    )
    total = await db.scalar(select(func.count()).where(AlertEvent.alert_id == alert.id))
    intel = await db.get(IpIntel, alert.source_ip) if alert.source_ip else None
    incident = await db.get(Incident, alert.incident_id) if alert.incident_id else None
    return AlertDetail(
        **AlertOut.model_validate(alert).model_dump(),
        rule_title=rule.title if rule else alert.rule_key,
        stage=rule.stage if rule else None,
        ip_risk=intel.risk_score if intel else None,
        ip_country=intel.country_code if intel else None,
        ip_watchlisted=bool(intel and intel.watchlisted),
        incident_title=incident.title if incident else None,
        evidence=[EventOut.model_validate(e) for e in evidence],
        evidence_total=total or 0,
        timeline=await _timeline(db, alert),
    )


async def _finish(db: AsyncSession, alert: Alert) -> None:
    alert.updated_at = utcnow()
    await db.flush()
    publish(db, "alert.updated", pushed(AlertOut.model_validate(alert)))
    await db.commit()


async def change_status(
    db: AsyncSession, actor: Actor, alert_id: uuid.UUID, status: AlertStatus, reason: str | None
) -> None:
    alert = await load(db, alert_id, lock=True)
    before = alert.status
    if before == status:
        raise AppError(409, "no_change", "The alert already has this status.")
    if status in ACTIVE_ALERT_STATUSES and before not in ACTIVE_ALERT_STATUSES:
        twin = await db.scalar(
            select(Alert.id).where(
                Alert.dedup_key == alert.dedup_key, Alert.status.in_(ACTIVE_ALERT_STATUSES)
            )
        )
        if twin:
            raise AppError(
                409, "active_duplicate", "A newer alert for the same activity is already open."
            )
    alert.status = status
    closing = status not in ACTIVE_ALERT_STATUSES
    alert.resolved_at = utcnow() if closing else None
    alert.resolution_reason = reason if closing else None
    details: dict[str, Any] = {"before": {"status": before}, "after": {"status": status}}
    if reason:
        details["reason"] = reason
    audit.record(db, "alert.status_change", actor, target=("alert", alert.id), details=details)
    await db.flush()
    if alert.source_ip:
        await scoring.recompute(db, [str(alert.source_ip)], utcnow())
    await _finish(db, alert)


async def assign(
    db: AsyncSession, actor: Actor, alert_id: uuid.UUID, user_id: uuid.UUID | None
) -> None:
    alert = await load(db, alert_id, lock=True)
    user = await active_user(db, user_id)
    before = alert.assignee.username if alert.assignee else None
    alert.assigned_to = user.id if user else None
    alert.assignee = user
    after = user.username if user else None
    if before != after:
        details = {"before": {"assignee": before}, "after": {"assignee": after}}
        audit.record(db, "alert.assign", actor, target=("alert", alert.id), details=details)
    await _finish(db, alert)


async def active_user(db: AsyncSession, user_id: uuid.UUID | None) -> User | None:
    if user_id is None:
        return None
    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError(422, "bad_assignee", "That person does not have an active account.")
    return user


async def add_note(db: AsyncSession, actor: Actor, alert_id: uuid.UUID, body: str) -> AlertNote:
    alert = await load(db, alert_id, lock=True)
    note = AlertNote(alert_id=alert.id, author_id=actor.id, body=body)
    db.add(note)
    await db.flush()
    audit.record(
        db, "alert.note_add", actor, target=("alert", alert.id), details={"note_id": str(note.id)}
    )
    await _finish(db, alert)
    return note
