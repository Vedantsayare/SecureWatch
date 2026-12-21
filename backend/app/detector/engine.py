"""Turns new events into alerts, incidents and scores, one transaction per batch."""

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.db.base import utcnow
from app.db.models import (
    Alert,
    AlertEvent,
    DetectionRule,
    DetectorState,
    Event,
    Incident,
    IpIntel,
)
from app.db.models.enums import ACTIVE_ALERT_STATUSES, AlertStatus, EventType, Severity
from app.db.session import publish
from app.detector import incidents, scoring
from app.detector.evaluator import BASELINE, ActiveRule, Evaluator, to_ev
from app.detector.rules import RULES, validate_params
from app.detector.types import Ev, Finding
from app.schemas.alerts import AlertOut, IncidentOut, pushed
from app.services import settings as settings_service


@dataclass(slots=True)
class Match:
    """All findings of one batch that belong to the same alert."""

    latest: Finding
    severity: Severity
    threshold: int
    evidence: dict[int, Ev] = field(default_factory=dict)
    triggers: dict[int, Ev] = field(default_factory=dict)


@dataclass(slots=True, frozen=True)
class Raised:
    """An alert worth telling people about."""

    alert_id: UUID
    severity: Severity
    rule_key: str
    escalated: bool


class Engine:
    def __init__(self, clock: Callable[[], datetime] = utcnow) -> None:
        self.clock = clock
        self.evaluator = Evaluator([])
        self.cursor = 0

    # --- State --------------------------------------------------------------

    async def load(self, db: AsyncSession) -> None:
        """Read rules, business hours and watchlist, then rebuild all windows."""
        settings = await settings_service.get_all(db)
        rules = []
        for row in await db.scalars(select(DetectionRule).where(DetectionRule.enabled)):
            rule = RULES.get(row.key)
            if rule is None:
                continue
            params = validate_params(rule, row.params)
            params["business_hours"] = settings["business_hours"]
            rules.append(ActiveRule(rule, params))
        self.evaluator = Evaluator(rules)
        self.cursor = (await self.state(db)).last_event_id
        await self._load_watchlist(db)
        await self._warm(db)

    async def state(self, db: AsyncSession, lock: bool = False) -> DetectorState:
        await db.execute(
            insert(DetectorState).values(id=1, last_event_id=0).on_conflict_do_nothing()
        )
        query = select(DetectorState).execution_options(populate_existing=True)
        return (await db.scalars(query.with_for_update() if lock else query)).one()

    async def _load_watchlist(self, db: AsyncSession) -> None:
        rows = await db.execute(
            select(IpIntel.ip, IpIntel.watch_reason).where(
                IpIntel.watchlisted,
                or_(IpIntel.watch_expires_at.is_(None), IpIntel.watch_expires_at > self.clock()),
            )
        )
        self.evaluator.windows.watchlist = {str(ip): reason for ip, reason in rows}

    async def _warm(self, db: AsyncSession) -> None:
        now, windows = self.clock(), self.evaluator.windows
        seen = Event.id <= self.cursor
        start = now - self.evaluator.retention
        logins = await db.execute(
            select(Event.username, Event.source_ip, func.min(Event.occurred_at))
            .where(seen, Event.event_type == EventType.login_success, Event.username.is_not(None))
            .group_by(Event.username, Event.source_ip)
        )
        for username, ip, first in logins:
            windows.learn_login(username, str(ip), first)
        hour = func.date_trunc("hour", Event.occurred_at, "UTC")
        for event_type, bucket, count in await db.execute(
            select(Event.event_type, hour, func.count())
            .where(seen, Event.occurred_at > now - BASELINE, Event.occurred_at <= start)
            .group_by(Event.event_type, hour)
        ):
            windows.count_hour(event_type, bucket, count)
        recent = await db.stream_scalars(
            select(Event)
            .where(seen, Event.occurred_at > start)
            .order_by(Event.occurred_at, Event.id)
            .execution_options(yield_per=1000)
        )
        async for row in recent:
            self.evaluator.warm([to_ev(row)])

    # --- Batches --------------------------------------------------------------

    async def run_batch(self, db: AsyncSession, limit: int = 500) -> tuple[int, list[Raised]]:
        """Process the next unseen events and commit. Returns how many there were."""
        state = await self.state(db, lock=True)
        if state.last_event_id != self.cursor:
            # The sample data generator moved the cursor under us.
            await self.load(db)
        rows = list(
            await db.scalars(
                select(Event).where(Event.id > self.cursor).order_by(Event.id).limit(limit)
            )
        )
        if not rows:
            await db.rollback()
            return 0, []
        raised = await self.process(db, rows)
        state.last_event_id = rows[-1].id
        await db.commit()
        self.cursor = rows[-1].id
        return len(rows), raised

    async def process(self, db: AsyncSession, rows: Sequence[Event]) -> list[Raised]:
        """Evaluate rows and write the results. The caller commits."""
        findings: list[Finding] = []
        for ev in sorted((to_ev(r) for r in rows), key=lambda e: (e.at, e.id)):
            findings += self.evaluator.feed(ev)
        await self._count_addresses(db, rows)
        return await self._apply(db, self._group(findings))

    async def sweep(self, db: AsyncSession) -> list[Raised]:
        """Time-based work: window expiry, volume rules, score decay, stale incidents.

        The caller commits.
        """
        now = self.clock()
        await self._expire_watches(db, now)
        raised = await self._apply(db, self._group(self.evaluator.sweep(now)))
        await scoring.recompute_all(db, now)
        for incident in await incidents.close_stale(db, now):
            await self._publish_incident(db, incident)
        return raised

    async def _expire_watches(self, db: AsyncSession, now: datetime) -> None:
        expired = await db.scalars(
            update(IpIntel)
            .where(IpIntel.watchlisted, IpIntel.watch_expires_at <= now)
            .values(watchlisted=False, blocked=False)
            .returning(IpIntel.ip)
        )
        for ip in expired:
            self.evaluator.windows.watchlist.pop(str(ip), None)

    @staticmethod
    def _group(findings: list[Finding]) -> dict[str, Match]:
        matches: dict[str, Match] = {}
        for finding in findings:
            match = matches.get(finding.dedup_key)
            if match is None:
                match = Match(finding, finding.severity, finding.threshold)
                match.evidence = {e.id: e for e in finding.evidence()}
                matches[finding.dedup_key] = match
            match.latest = finding
            match.severity = max(match.severity, finding.severity, key=lambda s: s.rank)
            if finding.event:
                match.triggers[finding.event.id] = finding.event
        return matches

    async def _apply(self, db: AsyncSession, matches: dict[str, Match]) -> list[Raised]:
        if not matches:
            return []
        now = self.clock()
        query = (
            select(Alert)
            .where(Alert.dedup_key.in_(matches), Alert.status.in_(ACTIVE_ALERT_STATUSES))
            .order_by(Alert.id)
            .options(joinedload(Alert.assignee))
            .with_for_update(of=Alert)
            .execution_options(populate_existing=True)
        )
        active = {a.dedup_key: a for a in await db.scalars(query)}
        raised: list[Raised] = []
        changed: list[tuple[str, Alert]] = []
        touched: dict[UUID, Incident] = {}
        for key, match in matches.items():
            alert = active.get(key)
            if alert is not None:
                escalated = await self._extend(db, alert, match, now)
                changed.append(("alert.updated", alert))
            else:
                created = await self._create(db, key, match, now)
                if created is None:
                    continue
                alert, escalated = created, False
                changed.append(("alert.created", alert))
                incident = await incidents.correlate(db, alert, now)
                if incident is not None:
                    touched[incident.id] = incident
            if escalated or key not in active:
                raised.append(Raised(alert.id, Severity(alert.severity), alert.rule_key, escalated))
        await db.flush()
        stale = {a.incident_id for _, a in changed if a.incident_id} - touched.keys()
        for incident in await incidents.refresh_many(db, stale, now):
            touched[incident.id] = incident
        await scoring.recompute(db, {str(a.source_ip) for _, a in changed if a.source_ip}, now)
        await db.flush()
        for kind, alert in changed:
            publish(db, kind, pushed(AlertOut.model_validate(alert)))
        for incident in touched.values():
            await self._publish_incident(db, incident)
        return raised

    @staticmethod
    async def _link(db: AsyncSession, alert_id: UUID, event_ids: Sequence[int]) -> int:
        """Attach evidence. Returns how many links are new."""
        real = [i for i in event_ids if i > 0]
        if not real:
            return 0
        statement = insert(AlertEvent).values([{"alert_id": alert_id, "event_id": i} for i in real])
        added = await db.scalars(statement.on_conflict_do_nothing().returning(AlertEvent.event_id))
        return len(added.all())

    async def _extend(self, db: AsyncSession, alert: Alert, match: Match, now: datetime) -> bool:
        finding = match.latest
        if match.triggers:
            alert.event_count += await self._link(db, alert.id, list(match.triggers))
            alert.first_seen = min(alert.first_seen, *(e.at for e in match.triggers.values()))
        else:
            alert.event_count = max(alert.event_count, finding.count)
        alert.last_seen = max(alert.last_seen, finding.at)
        alert.description = finding.description
        alert.updated_at = now
        escalated = match.severity.rank > Severity(alert.severity).rank
        if escalated:
            alert.severity = match.severity
            alert.risk_points = scoring.WEIGHTS[match.severity]
        return escalated

    async def _create(
        self, db: AsyncSession, key: str, match: Match, now: datetime
    ) -> Alert | None:
        finding = match.latest
        events = {**match.evidence, **match.triggers}
        if events:
            events = await self._without_handled(db, key, events)
            if len(events) < match.threshold:
                return None
        times = [e.at for e in events.values()] or [finding.at]
        rule = RULES[finding.rule_key]
        alert = Alert(
            rule_key=finding.rule_key,
            title=finding.title[:200],
            description=finding.description,
            severity=match.severity,
            status=AlertStatus.open,
            source_ip=finding.source_ip,
            username=finding.username,
            first_seen=min(times),
            last_seen=max(*times, finding.at) if len(times) > 1 else max(times[0], finding.at),
            event_count=len(events) or finding.count,
            mitre_technique=rule.mitre,
            dedup_key=key,
            risk_points=scoring.WEIGHTS[match.severity],
            created_at=now,
            updated_at=now,
            assignee=None,
        )
        db.add(alert)
        await db.flush()
        await self._link(db, alert.id, list(events))
        return alert

    @staticmethod
    async def _without_handled(db: AsyncSession, key: str, events: dict[int, Ev]) -> dict[int, Ev]:
        """Drop events an analyst has already closed, so only fresh activity re-raises."""
        handled = await db.scalars(
            select(AlertEvent.event_id)
            .join(Alert, Alert.id == AlertEvent.alert_id)
            .where(Alert.dedup_key == key, AlertEvent.event_id.in_(events))
        )
        done = set(handled)
        return {i: e for i, e in events.items() if i not in done}

    @staticmethod
    async def _count_addresses(db: AsyncSession, rows: Sequence[Event]) -> None:
        by_ip: dict[str, list[Event]] = defaultdict(list)
        for row in rows:
            by_ip[str(row.source_ip)].append(row)
        values = [
            {
                "ip": ip,
                "first_seen": min(e.occurred_at for e in events),
                "last_seen": max(e.occurred_at for e in events),
                "event_count": len(events),
                "country_code": next((e.country_code for e in events if e.country_code), None),
                "risk_score": 0,
                "alert_count": 0,
            }
            for ip, events in sorted(by_ip.items())
        ]
        statement = insert(IpIntel).values(values)
        new = statement.excluded
        await db.execute(
            statement.on_conflict_do_update(
                index_elements=[IpIntel.ip],
                set_={
                    "first_seen": func.least(IpIntel.first_seen, new.first_seen),
                    "last_seen": func.greatest(IpIntel.last_seen, new.last_seen),
                    "event_count": IpIntel.event_count + new.event_count,
                    "country_code": func.coalesce(new.country_code, IpIntel.country_code),
                },
            )
        )

    @staticmethod
    async def _publish_incident(db: AsyncSession, incident: Incident) -> None:
        count = select(func.count()).where(Alert.incident_id == incident.id)
        await db.refresh(incident, ["assignee"])
        out = IncidentOut.model_validate(incident)
        out.alert_count = await db.scalar(count) or 0
        publish(db, "incident.updated", pushed(out))


async def purge(db: AsyncSession, retention_days: int, now: datetime) -> int:
    """Delete old events that no alert refers to, and yesterday's stream messages."""
    result = await db.execute(
        text(
            "delete from events where id in (select e.id from events e"
            " where e.occurred_at < :before"
            " and not exists (select 1 from alert_events a where a.event_id = e.id)"
            " limit 20000)"
        ),
        {"before": now - timedelta(days=retention_days)},
    )
    await db.execute(
        text("delete from stream_messages where created_at < :before"),
        {"before": now - timedelta(hours=6)},
    )
    await db.execute(
        text("delete from unknown_logins where updated_at < :before"),
        {"before": now - timedelta(days=1)},
    )
    await db.commit()
    return int(getattr(result, "rowcount", 0))
