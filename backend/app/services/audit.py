"""Append entries to the audit trail."""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.logging import redact
from app.db.models import AuditLog


def record(
    db: AsyncSession,
    action: str,
    actor: Actor | None = None,
    *,
    target: tuple[str, object] | None = None,
    outcome: str = "success",
    details: dict[str, Any] | None = None,
) -> None:
    """Add an entry to the caller's transaction, so the change and its record commit together."""
    write(
        db,
        action,
        actor_id=actor.id if actor else None,
        actor_username=actor.user.username if actor else None,
        ip=actor.ip if actor else None,
        user_agent=actor.user_agent if actor else None,
        target=target,
        outcome=outcome,
        details=details,
    )


def write(
    db: AsyncSession,
    action: str,
    *,
    actor_id: uuid.UUID | None,
    actor_username: str | None,
    ip: str | None,
    user_agent: str | None,
    target: tuple[str, object] | None = None,
    outcome: str = "success",
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditLog(
            action=action,
            actor_id=actor_id,
            actor_username=actor_username,
            source_ip=ip,
            user_agent=user_agent,
            target_type=target[0] if target else None,
            target_id=str(target[1]) if target else None,
            outcome=outcome,
            details=redact(details) if details else None,
        )
    )


def changes(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Only the fields that differ, as {"before": ..., "after": ...}."""
    keys = [k for k in after if before.get(k) != after[k]]
    return {"before": {k: before.get(k) for k in keys}, "after": {k: after[k] for k in keys}}
