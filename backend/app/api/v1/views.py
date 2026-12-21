"""Saved filter views, private to each user."""

from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import func, select

from app.core.deps import AnyActor, DbSession
from app.core.errors import AppError, not_found
from app.db.models import SavedView
from app.schemas.platform import ViewIn, ViewOut

router = APIRouter(prefix="/views", tags=["views"])

MAX_VIEWS = 50


@router.get("")
async def list_views(actor: AnyActor, db: DbSession) -> list[ViewOut]:
    query = select(SavedView).where(SavedView.user_id == actor.id).order_by(SavedView.name)
    return [ViewOut.model_validate(v) for v in await db.scalars(query)]


@router.post("", status_code=201)
async def create_view(data: ViewIn, actor: AnyActor, db: DbSession) -> ViewOut:
    count = await db.scalar(select(func.count()).where(SavedView.user_id == actor.id)) or 0
    if count >= MAX_VIEWS:
        raise AppError(409, "too_many_views", "Delete a saved view before adding another.")
    view = SavedView(user_id=actor.id, **data.model_dump())
    db.add(view)
    await db.commit()
    return ViewOut.model_validate(view)


async def _own_view(db: DbSession, actor: AnyActor, view_id: UUID) -> SavedView:
    view = await db.scalar(
        select(SavedView).where(SavedView.id == view_id, SavedView.user_id == actor.id)
    )
    if view is None:
        raise not_found("View")
    return view


@router.patch("/{view_id}")
async def update_view(view_id: UUID, data: ViewIn, actor: AnyActor, db: DbSession) -> ViewOut:
    view = await _own_view(db, actor, view_id)
    view.page, view.name, view.query = data.page, data.name, dict(data.query)
    await db.commit()
    return ViewOut.model_validate(view)


@router.delete("/{view_id}", status_code=204)
async def delete_view(view_id: UUID, actor: AnyActor, db: DbSession) -> None:
    await db.delete(await _own_view(db, actor, view_id))
    await db.commit()
