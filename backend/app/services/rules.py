"""Rule configuration and backtesting."""

import asyncio
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.errors import AppError, not_found
from app.db.base import utcnow
from app.db.models import Alert, DetectionRule, Event, IpIntel, User
from app.db.models.enums import EventType, Severity
from app.detector.evaluator import BASELINE, ActiveRule, Evaluator, to_ev
from app.detector.rules import CATALOGUE, RULES, default_params, validate_params
from app.detector.types import Ev, Finding
from app.detector.windows import hour_of
from app.schemas.platform import BacktestAlert, BacktestOut, ParamOut, RuleOut, RuleUpdate
from app.services import audit
from app.services import settings as settings_service

BACKTEST_EVENT_LIMIT = 200_000
# With nobody closing alerts during a replay, a quiet hour separates one alert from the next.
QUIET_GAP = timedelta(hours=1)


async def sync_catalogue(db: AsyncSession) -> None:
    """Make sure every rule has a row. Existing settings are left alone."""
    for rule in CATALOGUE:
        values = {
            "id": uuid.uuid4(),
            "key": rule.key,
            "title": rule.title,
            "description": rule.description,
            "enabled": True,
            "severity_default": rule.severity,
            "params": default_params(rule),
            "mitre_technique": rule.mitre,
            "kill_chain_stage": rule.stage,
        }
        await db.execute(
            insert(DetectionRule)
            .values(**values)
            .on_conflict_do_update(
                index_elements=[DetectionRule.key],
                set_={"title": rule.title, "description": rule.description},
            )
        )


async def list_rules(db: AsyncSession, only: uuid.UUID | None = None) -> list[RuleOut]:
    week = utcnow() - timedelta(days=7)
    stats = {
        key: (last, recent)
        for key, last, recent in await db.execute(
            select(
                Alert.rule_key,
                func.max(Alert.last_seen),
                func.count().filter(Alert.created_at > week),
            ).group_by(Alert.rule_key)
        )
    }
    query = select(DetectionRule, User.username).outerjoin(
        User, User.id == DetectionRule.updated_by
    )
    if only:
        query = query.where(DetectionRule.id == only)
    out = {}
    for row, editor in await db.execute(query):
        rule = RULES.get(row.key)
        if rule is None:
            continue
        last, recent = stats.get(row.key, (None, 0))
        out[row.key] = RuleOut(
            id=row.id,
            key=row.key,
            title=row.title,
            description=row.description,
            enabled=row.enabled,
            severity_default=Severity(row.severity_default),
            params={**default_params(rule), **row.params},
            fields=[
                ParamOut(
                    name=name,
                    label=p.label,
                    kind=p.kind,
                    minimum=p.minimum,
                    maximum=p.maximum,
                    default=p.default,
                    help=p.help,
                )
                for name, p in rule.params.items()
            ],
            mitre_technique=row.mitre_technique,
            kill_chain_stage=rule.stage,
            updated_at=row.updated_at,
            updated_by=editor,
            last_triggered=last,
            alerts_7d=recent,
        )
    return [out[r.key] for r in CATALOGUE if r.key in out]


async def update_rule(
    db: AsyncSession, actor: Actor, rule_id: uuid.UUID, data: RuleUpdate
) -> RuleOut:
    row = await db.get(DetectionRule, rule_id, with_for_update=True)
    if row is None or row.key not in RULES:
        raise not_found("Rule")
    target = ("rule", row.key)
    if data.params is not None:
        params = validate_params(RULES[row.key], data.params)
        diff = audit.changes(row.params, params)
        if diff["after"]:
            row.params = params
            audit.record(db, "rule.update", actor, target=target, details=diff)
    if data.enabled is not None and data.enabled != row.enabled:
        diff = audit.changes({"enabled": row.enabled}, {"enabled": data.enabled})
        row.enabled = data.enabled
        audit.record(db, "rule.toggle", actor, target=target, details=diff)
    row.updated_by = actor.id
    await settings_service.notify_rules(db)
    await db.commit()
    return (await list_rules(db, rule_id))[0]


# --- Backtest ---------------------------------------------------------------------


def _replay(
    evaluator: Evaluator, events: list[Ev], start: datetime, end: datetime
) -> list[BacktestAlert]:
    """Runs in a worker thread: pure computation, no database, no writes."""
    current: dict[str, BacktestAlert] = {}
    done: list[BacktestAlert] = []

    def absorb(findings: list[Finding]) -> None:
        for f in findings:
            alert = current.get(f.dedup_key)
            if alert is not None and f.at - alert.last_seen <= QUIET_GAP:
                alert.last_seen = f.at
                alert.event_count = max(alert.event_count + bool(f.event), f.count)
                alert.description = f.description
                alert.severity = max(alert.severity, f.severity, key=lambda s: s.rank)
                continue
            evidence = f.evidence()
            alert = BacktestAlert(
                title=f.title,
                description=f.description,
                severity=f.severity,
                source_ip=f.source_ip,
                username=f.username,
                first_seen=min((e.at for e in evidence), default=f.at),
                last_seen=f.at,
                event_count=max(len(evidence), 1) if f.event else f.count,
            )
            current[f.dedup_key] = alert
            done.append(alert)

    tick = hour_of(start) + timedelta(hours=1)
    for ev in events:
        while ev.at >= tick:
            absorb(evaluator.sweep(tick - timedelta(seconds=1)))
            tick += timedelta(hours=1)
        findings = evaluator.feed(ev)
        if ev.at >= start:
            absorb(findings)
    absorb(evaluator.sweep(end))
    return sorted(done, key=lambda a: a.last_seen, reverse=True)


async def backtest(
    db: AsyncSession, rule_id: uuid.UUID, params: dict[str, Any], days: int
) -> BacktestOut:
    row = await db.get(DetectionRule, rule_id)
    if row is None or row.key not in RULES:
        raise not_found("Rule")
    rule = RULES[row.key]
    checked = validate_params(rule, {**row.params, **params})
    checked["business_hours"] = (await settings_service.get_all(db))["business_hours"]
    evaluator = Evaluator([ActiveRule(rule, checked)])
    end = utcnow()
    start = end - timedelta(days=days)
    lead_in = start - evaluator.retention

    windows = evaluator.windows
    watched = await db.execute(select(IpIntel.ip, IpIntel.watch_reason).where(IpIntel.watchlisted))
    windows.watchlist = {str(ip): reason for ip, reason in watched}
    for username, ip, first in await db.execute(
        select(Event.username, Event.source_ip, func.min(Event.occurred_at))
        .where(
            Event.event_type == EventType.login_success,
            Event.username.is_not(None),
            Event.occurred_at < lead_in,
        )
        .group_by(Event.username, Event.source_ip)
    ):
        windows.learn_login(username, str(ip), first)
    hour = func.date_trunc("hour", Event.occurred_at, "UTC")
    for event_type, bucket, count in await db.execute(
        select(Event.event_type, hour, func.count())
        .where(Event.occurred_at > lead_in - BASELINE, Event.occurred_at < lead_in)
        .group_by(Event.event_type, hour)
    ):
        windows.count_hour(event_type, bucket, count)

    query = (
        select(Event)
        .where(Event.occurred_at >= lead_in, Event.occurred_at <= end)
        .order_by(Event.occurred_at.desc(), Event.id.desc())
        .limit(BACKTEST_EVENT_LIMIT + 1)
        .execution_options(yield_per=2000)
    )
    relevant = _relevant_types(rule.key)
    if relevant:
        query = query.where(or_(*(Event.event_type == t for t in relevant)))
    events = [to_ev(r) async for r in await db.stream_scalars(query)]
    truncated = len(events) > BACKTEST_EVENT_LIMIT
    events = events[:BACKTEST_EVENT_LIMIT][::-1]
    if truncated:
        start = events[0].at
    alerts = await asyncio.to_thread(_replay, evaluator, events, start, end)
    return BacktestOut(
        days=days,
        events_checked=len(events),
        truncated=truncated,
        total=len(alerts),
        alerts=alerts[:100],
    )


def _relevant_types(key: str) -> list[EventType]:
    """Rules that only look at a few event types need not read the others."""
    failed, success = EventType.login_failed, EventType.login_success
    return {
        "brute_force": [failed],
        "credential_stuffing": [failed],
        "distributed_brute_force": [failed],
        "success_after_failures": [failed, success],
        "endpoint_enumeration": [EventType.not_found_enum],
        "privilege_escalation_chain": [success, EventType.privilege_change],
    }.get(key, [])


def require_known_keys(keys: list[str] | None) -> None:
    unknown = set(keys or []) - RULES.keys()
    if unknown:
        raise AppError(422, "bad_rule", f"Unknown rule: {', '.join(sorted(unknown))}.")
