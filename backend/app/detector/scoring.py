"""Risk score of an address: the decayed weight of its open alerts plus recent activity."""

import math
from collections import defaultdict
from collections.abc import Collection
from datetime import datetime, timedelta

from sqlalchemy import CompoundSelect, func, select, union
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Alert, Event, IpIntel
from app.db.models.enums import ACTIVE_ALERT_STATUSES, Severity

WEIGHTS = {Severity.critical: 40, Severity.high: 25, Severity.medium: 10, Severity.low: 3}
HALF_LIFE_HOURS = 24
MAX_BONUS = 5


def score(alerts: list[tuple[str, datetime]], events_last_hour: int, now: datetime) -> int:
    """`alerts` holds (severity, last_seen) of the open alerts."""
    points = 0.0
    for severity, last_seen in alerts:
        age = max((now - last_seen).total_seconds() / 3600, 0)
        points += WEIGHTS[Severity(severity)] * 0.5 ** (age / HALF_LIFE_HOURS)
    if alerts:
        points += min(MAX_BONUS, math.log2(1 + events_last_hour))
    return min(100, round(points))


async def recompute(db: AsyncSession, ips: Collection[str], now: datetime) -> None:
    if not ips:
        return
    active: dict[str, list[tuple[str, datetime]]] = defaultdict(list)
    totals: dict[str, int] = {}
    rows = await db.execute(
        select(Alert.source_ip, Alert.severity, Alert.last_seen).where(
            Alert.source_ip.in_(ips), Alert.status.in_(ACTIVE_ALERT_STATUSES)
        )
    )
    for ip, severity, last_seen in rows:
        active[str(ip)].append((severity, last_seen))
    for ip, count in await db.execute(
        select(Alert.source_ip, func.count())
        .where(Alert.source_ip.in_(ips))
        .group_by(Alert.source_ip)
    ):
        totals[str(ip)] = count
    hour = now - timedelta(hours=1)
    recent = {
        str(ip): count
        for ip, count in await db.execute(
            select(Event.source_ip, func.count())
            .where(Event.source_ip.in_(ips), Event.occurred_at > hour, Event.occurred_at <= now)
            .group_by(Event.source_ip)
        )
    }
    values = [
        {
            "ip": ip,
            "risk_score": score(active.get(ip, []), recent.get(ip, 0), now),
            "alert_count": totals.get(ip, 0),
            "event_count": 0,
        }
        for ip in sorted(ips)
    ]
    statement = insert(IpIntel).values(values)
    await db.execute(
        statement.on_conflict_do_update(
            index_elements=[IpIntel.ip],
            set_={
                "risk_score": statement.excluded.risk_score,
                "alert_count": statement.excluded.alert_count,
            },
        )
    )


async def recompute_all(db: AsyncSession, now: datetime) -> None:
    """Periodic decay for every address that has, or recently had, a score."""
    query: CompoundSelect[tuple[str]] = union(
        select(IpIntel.ip).where(IpIntel.risk_score > 0),
        select(Alert.source_ip).where(
            Alert.source_ip.is_not(None), Alert.status.in_(ACTIVE_ALERT_STATUSES)
        ),
    )
    ips = [str(ip) for ip in await db.scalars(query)]
    for i in range(0, len(ips), 1000):
        await recompute(db, ips[i : i + 1000], now)
