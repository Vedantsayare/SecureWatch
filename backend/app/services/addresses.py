"""Per-address profile, watchlist and blocklist."""

import ipaddress
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import TEXT, insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.deps import Actor
from app.core.errors import AppError, not_found
from app.db.base import utcnow
from app.db.models import Alert, Event, Incident, IpIntel
from app.schemas.alerts import IncidentOut, RelatedAlert
from app.schemas.platform import IpBucket, IpDetail, IpOut, WatchIn
from app.services import audit
from app.services.settings import notify_rules

TIMELINE_DAYS = 7
BUCKET = timedelta(hours=2)
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


async def search(db: AsyncSession, q: str | None, limit: int) -> list[IpIntel]:
    query = select(IpIntel).order_by(IpIntel.risk_score.desc(), IpIntel.last_seen.desc())
    if q:
        query = query.where(func.host(IpIntel.ip).cast(TEXT).startswith(q, autoescape=True))
    return list(await db.scalars(query.limit(limit)))


async def profile(db: AsyncSession, ip: str) -> IpDetail:
    intel = await db.get(IpIntel, ip)
    if intel is None:
        raise not_found("Address")
    now = utcnow()
    steps = timedelta(days=TIMELINE_DAYS) // BUCKET
    last = EPOCH + (now - EPOCH) // BUCKET * BUCKET
    starts = [last - BUCKET * i for i in reversed(range(steps))]
    types = await db.execute(
        select(Event.event_type, func.count())
        .where(Event.source_ip == ip)
        .group_by(Event.event_type)
        .order_by(func.count().desc())
    )
    names = await db.execute(
        select(Event.username, func.count())
        .where(Event.source_ip == ip, Event.username.is_not(None))
        .group_by(Event.username)
        .order_by(func.count().desc())
        .limit(20)
    )
    bucket = func.date_bin(BUCKET, Event.occurred_at, EPOCH).label("bucket")
    counted = await db.execute(
        select(bucket, func.count())
        .where(Event.source_ip == ip, Event.occurred_at >= starts[0])
        .group_by(bucket)
    )
    counts = dict(counted.tuples().all())
    day = await db.scalar(
        select(func.count()).where(
            Event.source_ip == ip, Event.occurred_at > now - timedelta(hours=24)
        )
    )
    alerts = list(
        await db.scalars(
            select(Alert).where(Alert.source_ip == ip).order_by(Alert.last_seen.desc()).limit(50)
        )
    )
    incident_ids = {a.incident_id for a in alerts if a.incident_id}
    incidents = await db.scalars(
        select(Incident)
        .options(joinedload(Incident.assignee))
        .where(or_(Incident.primary_ip == ip, Incident.id.in_(incident_ids)))
        .order_by(Incident.last_seen.desc())
        .limit(20)
    )
    return IpDetail(
        **IpOut.model_validate(intel).model_dump(),
        notes=intel.notes,
        events_24h=day or 0,
        event_types=dict(types.tuples().all()),
        usernames=[n for n, _ in names],
        timeline=[IpBucket(at=at, count=counts.get(at, 0)) for at in starts],
        alerts=[RelatedAlert.model_validate(a) for a in alerts],
        incidents=[IncidentOut.model_validate(i) for i in incidents],
    )


async def set_notes(db: AsyncSession, actor: Actor, ip: str, notes: str) -> None:
    intel = await db.get(IpIntel, ip, with_for_update=True)
    if intel is None:
        raise not_found("Address")
    details = audit.changes({"notes": intel.notes}, {"notes": notes or None})
    intel.notes = notes or None
    audit.record(db, "ip.update", actor, target=("ip", ip), details=details)
    await db.commit()


async def watchlist(db: AsyncSession) -> list[IpIntel]:
    query = (
        select(IpIntel)
        .where(
            IpIntel.watchlisted,
            or_(IpIntel.watch_expires_at.is_(None), IpIntel.watch_expires_at > utcnow()),
        )
        .order_by(IpIntel.risk_score.desc(), IpIntel.ip)
    )
    return list(await db.scalars(query))


async def watch(db: AsyncSession, actor: Actor, data: WatchIn) -> IpIntel:
    if data.expires_at and data.expires_at <= utcnow():
        raise AppError(422, "bad_expiry", "The end date is in the past.")
    if data.blocked and not _blockable(data.ip):
        raise AppError(
            422, "not_blockable", "Loopback and link-local addresses cannot be put on a blocklist."
        )
    await db.execute(
        insert(IpIntel)
        .values(ip=data.ip, risk_score=0, event_count=0, alert_count=0)
        .on_conflict_do_nothing()
    )
    intel = await db.get_one(IpIntel, data.ip, with_for_update=True)
    intel.watchlisted = True
    intel.blocked = data.blocked
    intel.watch_reason = data.reason
    intel.watch_expires_at = data.expires_at
    details = {
        "reason": data.reason,
        "blocked": data.blocked,
        "expires_at": data.expires_at.isoformat() if data.expires_at else None,
    }
    audit.record(db, "watchlist.add", actor, target=("ip", data.ip), details=details)
    await notify_rules(db)
    await db.commit()
    return intel


def _blockable(ip: str) -> bool:
    address = ipaddress.ip_address(ip)
    return not (address.is_loopback or address.is_link_local or address.is_unspecified)


async def unwatch(db: AsyncSession, actor: Actor, ip: str) -> None:
    intel = await db.get(IpIntel, ip, with_for_update=True)
    if intel is None or not intel.watchlisted:
        raise not_found("Watchlist entry")
    details = {"reason": intel.watch_reason, "blocked": intel.blocked}
    intel.watchlisted = intel.blocked = False
    intel.watch_reason = intel.watch_expires_at = None
    audit.record(db, "watchlist.remove", actor, target=("ip", ip), details=details)
    await notify_rules(db)
    await db.commit()


async def blocklist(db: AsyncSession) -> str:
    """One address per line, the format firewalls and proxies import directly."""
    rows = [str(i.ip) for i in await watchlist(db) if i.blocked]
    header = f"# SecureWatch blocklist, {len(rows)} addresses, {utcnow():%Y-%m-%dT%H:%M:%SZ}"
    return "\n".join([header, *sorted(rows)]) + "\n"
