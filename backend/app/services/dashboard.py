"""Figures for the overview screen."""

from datetime import datetime, timedelta

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.db.base import utcnow
from app.db.models import Alert, DetectorState, Event, IpIntel
from app.db.models.enums import ACTIVE_ALERT_STATUSES, AlertStatus, Severity
from app.schemas.alerts import AlertOut
from app.schemas.events import EventOut
from app.schemas.platform import (
    ActivityOut,
    AttentionOut,
    Figure,
    IpOut,
    SummaryOut,
    TimelineBucket,
    TimelineOut,
)

DAY = timedelta(hours=24)
WEEK = timedelta(days=7)
URGENT = (Severity.critical, Severity.high)
DETECTOR_SILENT = timedelta(seconds=120)


async def summary(db: AsyncSession) -> SummaryOut:
    now = utcnow()
    events = (
        await db.execute(
            select(
                func.count().filter(Event.occurred_at > now - DAY),
                func.count().filter(Event.occurred_at <= now - DAY),
            ).where(Event.occurred_at > now - 2 * DAY, Event.occurred_at <= now)
        )
    ).one()
    total = await db.scalar(select(func.count()).select_from(Event)) or 0

    active = Alert.status.in_(ACTIVE_ALERT_STATUSES)
    urgent = Alert.severity.in_(URGENT)
    yesterday = now - DAY
    active_then = and_(
        Alert.created_at <= yesterday,
        or_(Alert.resolved_at.is_(None), Alert.resolved_at > yesterday),
    )
    figures = (
        await db.execute(
            select(
                func.count().filter(active),
                func.count().filter(active_then),
                func.count().filter(active, urgent),
                func.count().filter(active_then, urgent),
                func.max(Alert.resolved_at),
            )
        )
    ).one()

    handled = func.extract("epoch", Alert.resolved_at - Alert.created_at) / 60
    recent = Alert.resolved_at > now - WEEK
    mttr = (
        await db.execute(
            select(func.avg(handled).filter(recent), func.avg(handled).filter(~recent)).where(
                Alert.status == AlertStatus.resolved, Alert.resolved_at > now - 2 * WEEK
            )
        )
    ).one()

    by_severity = dict.fromkeys(reversed(Severity), 0)
    for severity, count in await db.execute(
        select(Alert.severity, func.count()).where(active).group_by(Alert.severity)
    ):
        by_severity[Severity(severity)] = count
    by_status = dict.fromkeys(AlertStatus, 0)
    for status, count in await db.execute(
        select(Alert.status, func.count()).group_by(Alert.status)
    ):
        by_status[AlertStatus(status)] = count
    beat = await db.scalar(select(DetectorState.heartbeat_at))
    return SummaryOut(
        events_24h=Figure(value=events[0], previous=events[1]),
        events_total=total,
        open_alerts=Figure(value=figures[0], previous=figures[1]),
        urgent_open=Figure(value=figures[2], previous=figures[3]),
        mttr_minutes=Figure(value=_minutes(mttr[0]), previous=_minutes(mttr[1])),
        alerts_by_severity=by_severity,
        alerts_by_status=by_status,
        last_resolved_at=figures[4],
        detector_ok=beat is not None and now - beat < DETECTOR_SILENT,
    )


def _minutes(value: float | None) -> float | None:
    return round(float(value), 1) if value is not None else None


async def timeline(db: AsyncSession, hours: int) -> TimelineOut:
    """Stacked counts. Long ranges use wider buckets so the chart stays readable."""
    minutes = 60 if hours <= 48 else 180 if hours <= 168 else 360
    width = timedelta(minutes=minutes)
    now = utcnow()
    epoch = datetime(2000, 1, 1, tzinfo=now.tzinfo)
    last = epoch + ((now - epoch) // width) * width
    count = hours * 60 // minutes
    first = last - width * (count - 1)
    buckets = {first + width * i: TimelineBucket(at=first + width * i) for i in range(count)}
    rows = await db.execute(
        text(
            "select date_bin(:width, occurred_at, :epoch) as at, severity, count(*)"
            " from events where occurred_at >= :first and occurred_at <= :now group by 1, 2"
        ),
        {"width": width, "epoch": epoch, "first": first, "now": now},
    )
    for at, severity, n in rows:
        setattr(buckets[at], severity, n)
    return TimelineOut(hours=hours, bucket_minutes=minutes, buckets=list(buckets.values()))


async def top_sources(db: AsyncSession, limit: int) -> list[IpOut]:
    rows = await db.scalars(
        select(IpIntel)
        .where(IpIntel.risk_score > 0)
        .order_by(IpIntel.risk_score.desc(), IpIntel.last_seen.desc())
        .limit(limit)
    )
    return [IpOut.model_validate(r) for r in rows]


async def attention(db: AsyncSession) -> AttentionOut:
    clauses = (
        Alert.status == AlertStatus.open,
        Alert.assigned_to.is_(None),
        Alert.severity.in_(URGENT),
    )
    total = await db.scalar(select(func.count()).select_from(Alert).where(*clauses)) or 0
    # "critical" sorts before "high", which is exactly the order wanted here.
    alerts = await db.scalars(
        select(Alert)
        .where(*clauses)
        .options(joinedload(Alert.assignee))
        .order_by(Alert.severity, Alert.last_seen.desc())
        .limit(3)
    )
    return AttentionOut(
        alerts=[AlertOut.model_validate(a) for a in alerts],
        alerts_total=total,
        addresses=await top_sources(db, 3),
    )


async def activity(db: AsyncSession) -> ActivityOut:
    alerts = await db.scalars(
        select(Alert).options(joinedload(Alert.assignee)).order_by(Alert.last_seen.desc()).limit(8)
    )
    events = await db.scalars(
        select(Event).order_by(Event.occurred_at.desc(), Event.id.desc()).limit(10)
    )
    return ActivityOut(
        alerts=[AlertOut.model_validate(a) for a in alerts],
        events=[EventOut.model_validate(e) for e in events],
    )
