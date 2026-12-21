"""Register and revoke sensors."""

import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.deps import Actor
from app.core.errors import AppError, not_found
from app.db.base import utcnow
from app.db.models import Event, Sensor
from app.db.models.enums import SensorKind
from app.schemas.events import SensorOut
from app.services import audit


async def list_sensors(db: AsyncSession) -> list[SensorOut]:
    now = utcnow()
    recent = Event.received_at > now - timedelta(minutes=5)
    counts = await db.execute(
        select(Event.sensor_id, func.count(), func.count().filter(recent))
        .where(Event.received_at > now - timedelta(hours=24))
        .group_by(Event.sensor_id)
    )
    by_sensor = {row[0]: (row[1], row[2]) for row in counts}
    rows = []
    order = (Sensor.is_active.desc(), Sensor.created_at.desc())
    for sensor in await db.scalars(select(Sensor).order_by(*order)):
        out = SensorOut.model_validate(sensor)
        day, five = by_sensor.get(sensor.id, (0, 0))
        out.events_24h, out.events_per_minute = day, round(five / 5, 1)
        rows.append(out)
    return rows


async def add_sensor(
    db: AsyncSession, name: str, kind: SensorKind, created_by: uuid.UUID | None
) -> tuple[Sensor, str]:
    key, prefix = security.new_api_key()
    sensor = Sensor(
        name=name,
        kind=kind,
        api_key_hash=security.digest(key),
        key_prefix=prefix,
        created_by=created_by,
    )
    db.add(sensor)
    await db.flush()
    return sensor, key


async def create_sensor(
    db: AsyncSession, actor: Actor, name: str, kind: SensorKind
) -> tuple[Sensor, str]:
    sensor, key = await add_sensor(db, name, kind, actor.id)
    details = {"name": name, "kind": kind, "prefix": sensor.key_prefix}
    audit.record(db, "sensor.create", actor, target=("sensor", sensor.id), details=details)
    await db.commit()
    return sensor, key


async def revoke_sensor(db: AsyncSession, actor: Actor, sensor_id: uuid.UUID) -> None:
    sensor = await db.get(Sensor, sensor_id)
    if sensor is None:
        raise not_found("Sensor")
    if not sensor.is_active:
        raise AppError(409, "already_revoked", "This sensor is already revoked.")
    sensor.is_active = False
    details = {"name": sensor.name, "prefix": sensor.key_prefix}
    audit.record(db, "sensor.revoke", actor, target=("sensor", sensor.id), details=details)
    await db.commit()
