"""User administration (admin only)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.core.deps import AdminActor, DbSession
from app.core.ratelimit import limiter, password_limit
from app.schemas.common import SearchText
from app.schemas.identity import UserCreate, UserOut, UserUpdate
from app.services import users as service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("")
async def list_users(
    _: AdminActor, db: DbSession, q: Annotated[SearchText | None, Query()] = None
) -> list[UserOut]:
    return [UserOut.model_validate(u) for u in await service.list_users(db, q)]


@router.post("", status_code=201)
@limiter.limit(password_limit)
async def create_user(
    request: Request, data: UserCreate, actor: AdminActor, db: DbSession
) -> UserOut:
    return UserOut.model_validate(await service.create_user(db, actor, data))


@router.get("/{user_id}")
async def get_user(user_id: UUID, _: AdminActor, db: DbSession) -> UserOut:
    return UserOut.model_validate(await service.get_user(db, user_id))


@router.patch("/{user_id}")
async def update_user(user_id: UUID, data: UserUpdate, actor: AdminActor, db: DbSession) -> UserOut:
    return UserOut.model_validate(await service.update_user(db, actor, user_id, data))


@router.delete("/{user_id}", status_code=204)
async def deactivate_user(user_id: UUID, actor: AdminActor, db: DbSession) -> None:
    """Deactivate. Accounts are never deleted, so history keeps its author."""
    await service.update_user(db, actor, user_id, UserUpdate(is_active=False))


@router.post("/{user_id}/unlock")
async def unlock_user(user_id: UUID, actor: AdminActor, db: DbSession) -> UserOut:
    return UserOut.model_validate(await service.unlock_user(db, actor, user_id))
