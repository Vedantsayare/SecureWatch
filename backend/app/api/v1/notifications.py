"""Notification channels, routing and the delivery log (admin only)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.core.deps import AdminActor, DbSession
from app.core.ratelimit import limiter
from app.schemas.common import Page
from app.schemas.platform import (
    ChannelIn,
    ChannelOut,
    ChannelUpdate,
    DeliveryOut,
    NotifyRuleIn,
    NotifyRuleOut,
)
from app.services import notifications as service

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("/channels")
async def list_channels(_: AdminActor, db: DbSession) -> list[ChannelOut]:
    return await service.list_channels(db)


@router.post("/channels", status_code=201)
async def create_channel(data: ChannelIn, actor: AdminActor, db: DbSession) -> ChannelOut:
    return await service.create_channel(db, actor, data)


@router.patch("/channels/{channel_id}")
async def update_channel(
    channel_id: UUID, data: ChannelUpdate, actor: AdminActor, db: DbSession
) -> ChannelOut:
    return await service.update_channel(db, actor, channel_id, data)


@router.delete("/channels/{channel_id}", status_code=204)
async def delete_channel(channel_id: UUID, actor: AdminActor, db: DbSession) -> None:
    await service.delete_channel(db, actor, channel_id)


@router.post("/channels/{channel_id}/test")
@limiter.limit("10/minute")
async def test_channel(
    request: Request, channel_id: UUID, actor: AdminActor, db: DbSession
) -> DeliveryOut:
    """Send a test message now and return the result."""
    return await service.test_channel(db, actor, channel_id)


@router.get("/rules")
async def list_routes(_: AdminActor, db: DbSession) -> list[NotifyRuleOut]:
    return [NotifyRuleOut.model_validate(r) for r in await service.list_routes(db)]


@router.post("/rules", status_code=201)
async def create_route(data: NotifyRuleIn, actor: AdminActor, db: DbSession) -> NotifyRuleOut:
    return NotifyRuleOut.model_validate(await service.create_route(db, actor, data))


@router.delete("/rules/{route_id}", status_code=204)
async def delete_route(route_id: UUID, actor: AdminActor, db: DbSession) -> None:
    await service.delete_route(db, actor, route_id)


@router.get("/deliveries")
async def list_deliveries(
    _: AdminActor,
    db: DbSession,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[DeliveryOut]:
    items, total = await service.list_deliveries(db, page, page_size)
    return Page(items=items, total=total, page=page, page_size=page_size)
