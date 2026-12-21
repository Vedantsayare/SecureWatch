"""Application settings (admin only)."""

from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings, is_placeholder
from app.core.deps import AdminActor, DbSession
from app.schemas.platform import SettingsOut, SettingsUpdate
from app.services import settings as service

router = APIRouter(prefix="/settings", tags=["settings"])


async def _out(db: AsyncSession) -> SettingsOut:
    env = get_settings()
    return SettingsOut(
        **await service.get_all(db),
        blocklist_url=f"{env.app_base_url.rstrip('/')}/api/v1/blocklist.txt",
        # The token itself lives in the environment and is never sent to a browser.
        blocklist_configured=not is_placeholder(env.blocklist_token.get_secret_value()),
        require_admin_mfa=env.require_admin_mfa,
        mail_configured=bool(env.smtp_host),
    )


@router.get("")
async def read_settings(_: AdminActor, db: DbSession) -> SettingsOut:
    return await _out(db)


@router.patch("")
async def update_settings(data: SettingsUpdate, actor: AdminActor, db: DbSession) -> SettingsOut:
    await service.update(db, actor, data.model_dump(exclude_none=True))
    return await _out(db)
