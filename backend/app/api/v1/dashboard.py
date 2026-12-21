"""Overview figures."""

from enum import IntEnum
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.deps import AnyActor, DbSession
from app.schemas.platform import ActivityOut, AttentionOut, IpOut, SummaryOut, TimelineOut
from app.services import dashboard as service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


class Range(IntEnum):
    """Hours covered by the timeline."""

    day = 24
    week = 168
    fortnight = 336


@router.get("/summary")
async def summary(_: AnyActor, db: DbSession) -> SummaryOut:
    return await service.summary(db)


@router.get("/timeline")
async def timeline(_: AnyActor, db: DbSession, hours: Range = Range.day) -> TimelineOut:
    return await service.timeline(db, hours)


@router.get("/top-sources")
async def top_sources(
    _: AnyActor, db: DbSession, limit: Annotated[int, Query(ge=1, le=20)] = 5
) -> list[IpOut]:
    return await service.top_sources(db, limit)


@router.get("/attention")
async def attention(_: AnyActor, db: DbSession) -> AttentionOut:
    return await service.attention(db)


@router.get("/activity")
async def activity(_: AnyActor, db: DbSession) -> ActivityOut:
    return await service.activity(db)
