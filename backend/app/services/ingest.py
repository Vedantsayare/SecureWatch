"""Accept batches from sensors and hand them to the detector and to open browsers."""

import json
from datetime import timedelta
from typing import Any

from sqlalchemy import insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.errors import AppError
from app.db.base import utcnow
from app.db.models import Event, Sensor
from app.db.models.enums import EventType, Severity
from app.db.session import EVENTS_LOCK
from app.schemas.events import EventIn, IngestOut
from app.services import geoip

FUTURE_SKEW = timedelta(seconds=60)
MAX_AGE = timedelta(days=30)

DEFAULT_SEVERITY: dict[EventType, Severity] = {
    EventType.login_failed: Severity.low,
    EventType.login_success: Severity.low,
    EventType.unauthorized_access: Severity.low,
    EventType.forbidden_access: Severity.medium,
    EventType.not_found_enum: Severity.low,
    EventType.sql_injection_attempt: Severity.high,
    EventType.xss_attempt: Severity.high,
    EventType.path_traversal_attempt: Severity.high,
    EventType.rate_limit_exceeded: Severity.medium,
    EventType.privilege_change: Severity.high,
    EventType.suspicious_file_access: Severity.medium,
    EventType.mfa_failed: Severity.medium,
    EventType.password_reset_request: Severity.low,
    EventType.port_scan: Severity.medium,
}


async def authenticate_sensor(db: AsyncSession, api_key: str) -> Sensor:
    prefix, _, secret = api_key.partition(".")
    sensor = None
    if secret:
        sensor = await db.scalar(select(Sensor).where(Sensor.key_prefix == prefix[:16]))
    # Digests of equal length; comparing them leaks nothing about the key itself.
    if sensor is None or not sensor.is_active or sensor.api_key_hash != security.digest(api_key):
        raise AppError(401, "invalid_api_key", "The API key is missing, wrong or revoked.")
    return sensor


async def insert_events(db: AsyncSession, rows: list[dict[str, Any]]) -> tuple[int, int]:
    """Insert and announce rows. The caller must commit straight away: a lock is held."""
    await db.execute(text("select pg_advisory_xact_lock(:k)"), {"k": EVENTS_LOCK})
    ids = (await db.scalars(insert(Event).returning(Event.id), rows)).all()
    bounds = (min(ids), max(ids))
    await db.execute(text("select pg_notify('events', :p)"), {"p": json.dumps(bounds)})
    return bounds


async def ingest(db: AsyncSession, sensor: Sensor, events: list[EventIn]) -> IngestOut:
    now = utcnow()
    for i, ev in enumerate(events):
        if ev.occurred_at > now + FUTURE_SKEW:
            raise AppError(422, "future_timestamp", f"events.{i}.occurred_at is in the future.")
        if ev.occurred_at < now - MAX_AGE:
            raise AppError(422, "too_old", f"events.{i}.occurred_at is older than 30 days.")
    rows = [
        {
            **ev.model_dump(),
            "severity": ev.severity or DEFAULT_SEVERITY[ev.event_type],
            "username": ev.username.lower() if ev.username else None,
            "country_code": geoip.country(ev.source_ip),
            "sensor_id": sensor.id,
            "received_at": now,
        }
        for ev in events
    ]
    await db.execute(update(Sensor).where(Sensor.id == sensor.id).values(last_seen_at=now))
    first, last = await insert_events(db, rows)
    await db.commit()
    return IngestOut(accepted=len(rows), first_id=first, last_id=last)
