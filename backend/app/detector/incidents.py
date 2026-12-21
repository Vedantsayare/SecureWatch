"""Group related alerts into incidents and describe what happened."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Alert, Incident
from app.db.models.enums import ACTIVE_ALERT_STATUSES, IncidentStatus, Severity, Stage
from app.detector.rules import RULES

JOIN_WINDOW = timedelta(hours=6)
STALE_AFTER = timedelta(hours=24)


def stage_of(rule_key: str) -> Stage:
    rule = RULES.get(rule_key)
    return rule.stage if rule else Stage.recon


def _phrase(alert: Alert) -> str:
    n = alert.event_count
    match alert.rule_key:
        case "protected_endpoint_probing":
            area = alert.title.removeprefix("Probing of ").partition(" from ")[0]
            return f"probing of {area}"
        case "endpoint_enumeration":
            return "a search for hidden pages"
        case "brute_force":
            return f"{n} failed logins"
        case "credential_stuffing":
            return "failed logins across many accounts"
        case "distributed_brute_force":
            return f"failed logins as {alert.username} from many addresses"
        case "success_after_failures":
            return f"a successful login as {alert.username or 'an account'}"
        case "privilege_escalation_chain":
            return f"a privilege change by {alert.username}"
        case "injection_signatures":
            return "an injection attempt" if n == 1 else f"{n} injection attempts"
        case "off_hours_admin":
            return "admin access outside business hours"
        case "watchlist_hit":
            return "activity from a watched address"
        case _:
            return alert.title[:1].lower() + alert.title[1:]


def narrative(alerts: list[Alert]) -> str:
    """One sentence, in order: "Probing of /admin, then 23 failed logins, then ..."."""
    phrases: list[str] = []
    for alert in sorted(alerts, key=lambda a: (a.first_seen, a.last_seen)):
        phrase = _phrase(alert)
        if phrase not in phrases:
            phrases.append(phrase)
    text = ", then ".join(phrases)
    return f"{text[:1].upper()}{text[1:]}." if text else ""


def _title(stage: Stage, subject: str) -> str:
    kinds = {
        Stage.recon: "Reconnaissance",
        Stage.access: "Attempted break-in",
        Stage.compromise: "Likely compromise",
        Stage.impact: "Confirmed impact",
    }
    joiner = "of" if stage is Stage.compromise and not subject[:1].isdigit() else "from"
    return f"{kinds[stage]} {joiner} {subject}"


async def refresh(db: AsyncSession, incident: Incident, now: datetime) -> None:
    """Recalculate everything that is derived from the member alerts."""
    alerts = list(await db.scalars(select(Alert).where(Alert.incident_id == incident.id)))
    if not alerts:
        return
    incident.first_seen = min(a.first_seen for a in alerts)
    incident.last_seen = max(a.last_seen for a in alerts)
    severity = max((Severity(a.severity) for a in alerts), key=lambda s: s.rank)
    stage = max((stage_of(a.rule_key) for a in alerts), key=lambda s: s.rank)
    # An analyst may have raised either by hand; never lower it here.
    incident.severity = max(severity, Severity(incident.severity), key=lambda s: s.rank)
    if stage.rank > Stage(incident.stage).rank or not incident.title:
        subject = incident.primary_ip or next((a.username for a in alerts if a.username), "?")
        generated = {_title(s, str(subject)) for s in Stage}
        if not incident.title or incident.title in generated:
            incident.title = _title(stage, str(subject))
        incident.stage = stage
    incident.summary = narrative(alerts)
    incident.updated_at = now


async def correlate(db: AsyncSession, alert: Alert, now: datetime) -> Incident | None:
    """Attach a new alert to an incident. A lone alert stays on its own."""
    related = [Alert.source_ip == alert.source_ip] if alert.source_ip else []
    if alert.username:
        related.append(Alert.username == alert.username)
    if not related:
        return None
    neighbours = list(
        await db.scalars(
            select(Alert)
            .where(
                or_(*related),
                Alert.id != alert.id,
                Alert.last_seen >= alert.first_seen - JOIN_WINDOW,
                Alert.first_seen <= alert.last_seen + JOIN_WINDOW,
            )
            .order_by(Alert.last_seen.desc())
            .limit(50)
        )
    )
    if not neighbours:
        return None
    joined = [a.incident_id for a in neighbours if a.incident_id]
    incident = await db.scalar(
        select(Incident)
        .where(Incident.id.in_(joined), Incident.status != IncidentStatus.resolved)
        .order_by(Incident.last_seen.desc())
        .limit(1)
        .with_for_update()
    )
    if incident is None:
        loose = [
            a for a in neighbours if a.incident_id is None and a.status in ACTIVE_ALERT_STATUSES
        ]
        if not loose:
            return None
        incident = Incident(
            title="",
            severity=alert.severity,
            status=IncidentStatus.open,
            primary_ip=alert.source_ip or next((a.source_ip for a in loose if a.source_ip), None),
            first_seen=alert.first_seen,
            last_seen=alert.last_seen,
            stage=stage_of(alert.rule_key),
            created_at=now,
        )
        db.add(incident)
        await db.flush()
        for other in loose:
            other.incident_id = incident.id
    alert.incident_id = incident.id
    await db.flush()
    await refresh(db, incident, now)
    return incident


async def refresh_many(db: AsyncSession, ids: set[UUID], now: datetime) -> list[Incident]:
    if not ids:
        return []
    query = select(Incident).where(Incident.id.in_(ids)).order_by(Incident.id).with_for_update()
    incidents = list(await db.scalars(query))
    for incident in incidents:
        await refresh(db, incident, now)
    return incidents


async def close_stale(db: AsyncSession, now: datetime) -> list[Incident]:
    """Resolve quiet incidents whose alerts have all been dealt with."""
    has_active = exists().where(
        Alert.incident_id == Incident.id, Alert.status.in_(ACTIVE_ALERT_STATUSES)
    )
    query = select(Incident).where(
        Incident.status != IncidentStatus.resolved,
        Incident.last_seen < now - STALE_AFTER,
        ~has_active,
    )
    incidents = list(await db.scalars(query.with_for_update(skip_locked=True)))
    for incident in incidents:
        incident.status = IncidentStatus.resolved
        incident.updated_at = now
    return incidents
