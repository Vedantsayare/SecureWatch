"""Runtime settings that admins can change in the UI."""

from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.db.models import AppSetting
from app.services import audit

DEFAULTS: dict[str, Any] = {
    "business_hours": {
        "timezone": "UTC",
        "start": "07:00",
        "end": "20:00",
        "days": [1, 2, 3, 4, 5],
    },
    "retention_days": 90,
}


async def get_all(db: AsyncSession) -> dict[str, Any]:
    rows = {row.key: row.value for row in await db.scalars(select(AppSetting))}
    return {key: rows.get(key, default) for key, default in DEFAULTS.items()}


async def update(db: AsyncSession, actor: Actor, patch: dict[str, Any]) -> dict[str, Any]:
    before = await get_all(db)
    for key, value in patch.items():
        statement = insert(AppSetting).values(key=key, value=value, updated_by=actor.id)
        await db.execute(
            statement.on_conflict_do_update(
                index_elements=[AppSetting.key],
                set_={"value": value, "updated_by": actor.id, "updated_at": func.now()},
            )
        )
    after = {**before, **patch}
    diff = audit.changes(before, after)
    audit.record(db, "settings.update", actor, target=("settings", "app"), details=diff)
    await notify_rules(db)
    await db.commit()
    return after


async def notify_rules(db: AsyncSession) -> None:
    """Tell the detector that rules, the watchlist or business hours changed."""
    await db.execute(text("select pg_notify('rules', '')"))
