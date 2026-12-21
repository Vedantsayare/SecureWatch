"""Read, update and report on incidents."""

import re
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.deps import Actor
from app.core.errors import not_found
from app.db.base import utcnow
from app.db.models import Alert, AlertEvent, AuditLog, Event, Incident
from app.db.models.enums import IncidentStatus
from app.db.session import publish
from app.schemas.alerts import (
    IncidentDetail,
    IncidentOut,
    IncidentUpdate,
    RelatedAlert,
    TimelineEntry,
    pushed,
)
from app.services import audit
from app.services.alerts import active_user

alert_count = (
    select(func.count())
    .where(Alert.incident_id == Incident.id)
    .correlate(Incident)
    .scalar_subquery()
)


def _out(incident: Incident, count: int) -> IncidentOut:
    out = IncidentOut.model_validate(incident)
    out.alert_count = count
    return out


async def search(
    db: AsyncSession,
    *,
    status: list[IncidentStatus],
    q: str | None,
    ip: str | None,
    page: int,
    page_size: int,
) -> tuple[list[IncidentOut], int, dict[str, int]]:
    clauses = []
    if q:
        clauses.append(
            or_(
                Incident.title.icontains(q, autoescape=True),
                Incident.summary.icontains(q, autoescape=True),
            )
        )
    if ip:
        clauses.append(Incident.primary_ip == ip)
    counts = {s.value: 0 for s in IncidentStatus}
    for key, count in await db.execute(
        select(Incident.status, func.count()).where(*clauses).group_by(Incident.status)
    ):
        counts[key] = count
    total = sum(counts[s] for s in (status or list(IncidentStatus)))
    if status:
        clauses.append(Incident.status.in_(status))
    rows = await db.execute(
        select(Incident, alert_count)
        .where(*clauses)
        .options(joinedload(Incident.assignee))
        .order_by(Incident.last_seen.desc(), Incident.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return [_out(i, n) for i, n in rows], total, counts


async def _load(db: AsyncSession, incident_id: uuid.UUID, lock: bool = False) -> Incident:
    query = (
        select(Incident).options(joinedload(Incident.assignee)).where(Incident.id == incident_id)
    )
    if lock:
        query = query.with_for_update(of=Incident)
    incident = await db.scalar(query)
    if incident is None:
        raise not_found("Incident")
    return incident


async def detail(db: AsyncSession, incident_id: uuid.UUID) -> IncidentDetail:
    incident = await _load(db, incident_id)
    alerts = list(
        await db.scalars(
            select(Alert)
            .where(Alert.incident_id == incident.id)
            .order_by(Alert.first_seen, Alert.last_seen)
        )
    )
    evidence = select(AlertEvent.event_id).where(AlertEvent.alert_id.in_([a.id for a in alerts]))

    async def distinct(column: Any) -> list[str]:
        query = (
            select(column, func.count())
            .where(Event.id.in_(evidence), column.is_not(None))
            .group_by(column)
            .order_by(func.count().desc())
            .limit(30)
        )
        return [str(value) for value, _ in await db.execute(query)]

    timeline = [
        TimelineEntry(
            at=a.first_seen,
            kind="alert",
            text=a.title,
            body=a.description,
            severity=a.severity,
            alert_id=a.id,
        )
        for a in alerts
    ]
    for row in await db.scalars(
        select(AuditLog).where(
            AuditLog.target_type == "incident", AuditLog.target_id == str(incident.id)
        )
    ):
        timeline.append(
            TimelineEntry(
                at=row.occurred_at,
                kind="changed",
                actor=row.actor_username,
                text=_describe(row.details or {}),
            )
        )
    event_total = await db.scalar(select(func.count(func.distinct(evidence.subquery().c.event_id))))
    return IncidentDetail(
        **_out(incident, len(alerts)).model_dump(),
        alerts=[RelatedAlert.model_validate(a) for a in alerts],
        timeline=sorted(timeline, key=lambda e: e.at),
        usernames=await distinct(Event.username),
        endpoints=await distinct(Event.endpoint),
        addresses=await distinct(Event.source_ip),
        event_count=event_total or 0,
    )


def _describe(details: dict[str, Any]) -> str:
    after = details.get("after", {})
    parts = [
        f"{key.replace('_', ' ')} set to {str(value or 'none').replace('_', ' ')}"
        for key, value in after.items()
    ]
    text = ", ".join(parts) or "updated"
    return text[:1].upper() + text[1:]


async def update(
    db: AsyncSession, actor: Actor, incident_id: uuid.UUID, data: IncidentUpdate
) -> IncidentDetail:
    incident = await _load(db, incident_id, lock=True)
    patch = data.model_dump(exclude_unset=True)
    before = {
        "title": incident.title,
        "status": incident.status,
        "severity": incident.severity,
        "stage": incident.stage,
        "assignee": incident.assignee.username if incident.assignee else None,
    }
    if "assigned_to" in patch:
        user = await active_user(db, patch.pop("assigned_to"))
        incident.assigned_to = user.id if user else None
        incident.assignee = user
    for key, value in patch.items():
        if value is not None:
            setattr(incident, key, value)
    after = {k: getattr(incident, k) for k in ("title", "status", "severity", "stage")}
    after["assignee"] = incident.assignee.username if incident.assignee else None
    diff = audit.changes(before, after)
    if diff["after"]:
        audit.record(db, "incident.update", actor, target=("incident", incident.id), details=diff)
    incident.updated_at = utcnow()
    await db.flush()
    count = await db.scalar(select(func.count()).where(Alert.incident_id == incident.id)) or 0
    publish(db, "incident.updated", pushed(_out(incident, count)))
    await db.commit()
    return await detail(db, incident_id)


def _md(value: object) -> str:
    """Attacker-controlled text must not become Markdown or HTML in the report."""
    text = " ".join(str(value).split())
    return re.sub(r"([\\`*_{}\[\]<>#|!~])", r"\\\1", text)


def _when(at: datetime) -> str:
    return f"{at:%Y-%m-%d %H:%M:%S} UTC"


def report(incident: IncidentDetail) -> str:
    """A Markdown report that can be attached to a ticket."""
    owner = incident.assignee.username if incident.assignee else "nobody"
    lines = [
        f"# {_md(incident.title)}",
        "",
        _md(incident.summary),
        "",
        "| | |",
        "|---|---|",
        f"| Severity | {incident.severity.capitalize()} |",
        f"| Status | {incident.status.capitalize()} |",
        f"| Stage reached | {incident.stage.capitalize()} |",
        f"| Main address | {incident.primary_ip or 'several'} |",
        f"| First seen | {_when(incident.first_seen)} |",
        f"| Last seen | {_when(incident.last_seen)} |",
        f"| Assigned to | {_md(owner)} |",
        f"| Events | {incident.event_count} |",
        "",
        "## Timeline",
        "",
    ]
    for entry in incident.timeline:
        who = f" ({_md(entry.actor)})" if entry.actor else ""
        severity = f" [{entry.severity}]" if entry.severity else ""
        lines.append(f"- {_when(entry.at)}{severity} {_md(entry.text)}{who}")
        if entry.body:
            lines.append(f"  {_md(entry.body)}")
    for title, values in (
        ("Accounts involved", incident.usernames),
        ("Addresses involved", incident.addresses),
        ("Endpoints involved", incident.endpoints),
    ):
        if values:
            lines += ["", f"## {title}", "", *(f"- {_md(v)}" for v in values)]
    lines += ["", f"Generated by SecureWatch on {_when(utcnow())}.", ""]
    return "\n".join(lines)
