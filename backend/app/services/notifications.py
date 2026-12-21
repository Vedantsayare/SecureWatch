"""Manage channels and routing rules, and read the delivery log."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.config import get_settings
from app.core.deps import Actor
from app.core.errors import AppError, not_found
from app.db.base import utcnow
from app.db.models import Alert, NotificationChannel, NotificationDelivery, NotificationRule
from app.db.models.enums import ChannelKind
from app.detector.notifier import DeliveryError, deliver, resolve_target
from app.schemas.platform import (
    ChannelIn,
    ChannelOut,
    ChannelUpdate,
    DeliveryOut,
    NotifyRuleIn,
    check_target,
)
from app.services import audit
from app.services.rules import require_known_keys

AUDITED = ("name", "target", "format", "enabled")


def channel_out(channel: NotificationChannel) -> ChannelOut:
    values = {k: getattr(channel, k) for k in ("id", "kind", *AUDITED)}
    return ChannelOut(**values, has_secret=bool(channel.secret_enc))


async def _check_webhook(channel: NotificationChannel) -> None:
    if channel.kind == ChannelKind.webhook:
        try:
            await resolve_target(channel.target)
        except DeliveryError as exc:
            raise AppError(422, "bad_target", str(exc)) from exc


def _snapshot(channel: NotificationChannel) -> dict[str, Any]:
    return {k: getattr(channel, k) for k in AUDITED}


async def list_channels(db: AsyncSession) -> list[ChannelOut]:
    query = select(NotificationChannel).order_by(NotificationChannel.name)
    return [channel_out(c) for c in await db.scalars(query)]


async def _channel(db: AsyncSession, channel_id: uuid.UUID) -> NotificationChannel:
    channel = await db.get(NotificationChannel, channel_id)
    if channel is None:
        raise not_found("Channel")
    return channel


async def create_channel(db: AsyncSession, actor: Actor, data: ChannelIn) -> ChannelOut:
    channel = NotificationChannel(
        kind=data.kind,
        name=data.name,
        target=data.target,
        format=data.format,
        enabled=data.enabled,
        secret_enc=security.encrypt(data.secret) if data.secret else None,
    )
    await _check_webhook(channel)
    db.add(channel)
    await db.flush()
    details = {"kind": channel.kind, **_snapshot(channel)}
    audit.record(db, "channel.create", actor, target=("channel", channel.id), details=details)
    await db.commit()
    return channel_out(channel)


async def update_channel(
    db: AsyncSession, actor: Actor, channel_id: uuid.UUID, data: ChannelUpdate
) -> ChannelOut:
    channel = await _channel(db, channel_id)
    before = _snapshot(channel)
    patch = data.model_dump(exclude_none=True)
    secret = patch.pop("secret", None)
    if "target" in patch:
        try:
            check_target(channel.kind, patch["target"])
        except ValueError as exc:
            raise AppError(422, "bad_target", str(exc)) from exc
    for key, value in patch.items():
        setattr(channel, key, value)
    if "target" in patch:
        await _check_webhook(channel)
    details = audit.changes(before, _snapshot(channel))
    if secret:
        channel.secret_enc = security.encrypt(secret)
        details["signing_key_changed"] = True
    audit.record(db, "channel.update", actor, target=("channel", channel.id), details=details)
    await db.commit()
    return channel_out(channel)


async def delete_channel(db: AsyncSession, actor: Actor, channel_id: uuid.UUID) -> None:
    channel = await _channel(db, channel_id)
    details = _snapshot(channel)
    await db.delete(channel)
    audit.record(db, "channel.delete", actor, target=("channel", channel_id), details=details)
    await db.commit()


async def test_channel(db: AsyncSession, actor: Actor, channel_id: uuid.UUID) -> DeliveryOut:
    channel = await _channel(db, channel_id)
    now = utcnow().isoformat(timespec="seconds")
    facts = {
        "id": None,
        "title": "Test message from SecureWatch",
        "description": f"Sent by {actor.user.username} to check that this channel works.",
        "severity": "low",
        "status": "open",
        "rule": "test",
        "source_ip": None,
        "username": None,
        "first_seen": now,
        "last_seen": now,
        "event_count": 0,
        "url": get_settings().app_base_url.rstrip("/") + "/settings",
    }
    row = await deliver(db, channel, "SecureWatch test message", [facts], None, attempts=1)
    audit.record(
        db,
        "channel.test",
        actor,
        target=("channel", channel.id),
        outcome="success" if row.status == "sent" else "failure",
    )
    await db.commit()
    return _delivery(row, channel.name, None)


async def list_routes(db: AsyncSession) -> list[NotificationRule]:
    return list(await db.scalars(select(NotificationRule).order_by(NotificationRule.id)))


async def create_route(db: AsyncSession, actor: Actor, data: NotifyRuleIn) -> NotificationRule:
    await _channel(db, data.channel_id)
    require_known_keys(data.rule_keys)
    row = NotificationRule(**data.model_dump(), created_by=actor.id)
    db.add(row)
    await db.flush()
    _audit_route(db, actor, row, "added")
    await db.commit()
    return row


async def delete_route(db: AsyncSession, actor: Actor, route_id: uuid.UUID) -> None:
    row = await db.get(NotificationRule, route_id)
    if row is None:
        raise not_found("Routing rule")
    _audit_route(db, actor, row, "removed")
    await db.delete(row)
    await db.commit()


def _audit_route(db: AsyncSession, actor: Actor, row: NotificationRule, change: str) -> None:
    details = {"routing": change, "min_severity": row.min_severity, "rule_keys": row.rule_keys}
    audit.record(db, "channel.update", actor, target=("channel", row.channel_id), details=details)


def _delivery(row: NotificationDelivery, channel: str, title: str | None) -> DeliveryOut:
    return DeliveryOut(
        id=row.id,
        alert_id=row.alert_id,
        alert_title=title,
        channel_id=row.channel_id,
        channel_name=channel,
        status=row.status,
        attempt=row.attempt,
        error=row.error,
        sent_at=row.sent_at,
    )


async def list_deliveries(
    db: AsyncSession, page: int, page_size: int
) -> tuple[list[DeliveryOut], int]:
    total = await db.scalar(select(func.count()).select_from(NotificationDelivery)) or 0
    rows = await db.execute(
        select(NotificationDelivery, NotificationChannel.name, Alert.title)
        .join(NotificationChannel, NotificationChannel.id == NotificationDelivery.channel_id)
        .outerjoin(Alert, Alert.id == NotificationDelivery.alert_id)
        .order_by(NotificationDelivery.id.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return [_delivery(d, name, title) for d, name, title in rows], total
