"""Address profiles."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.core.deps import AnyActor, DbSession
from app.schemas.common import SearchText
from app.schemas.platform import IpDetail, IpOut, IpUpdate
from app.services import addresses as service
from app.services.iputil import parse_ip

router = APIRouter(prefix="/ips", tags=["ips"])


@router.get("")
async def search_ips(
    _: AnyActor,
    db: DbSession,
    q: Annotated[SearchText | None, Query(description="Start of an address")] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> list[IpOut]:
    return [IpOut.model_validate(r) for r in await service.search(db, q, limit)]


@router.get("/{ip}")
async def get_ip(ip: str, _: AnyActor, db: DbSession) -> IpDetail:
    return await service.profile(db, parse_ip(ip))


@router.patch("/{ip}", status_code=204)
async def update_ip(ip: str, data: IpUpdate, actor: AnyActor, db: DbSession) -> None:
    await service.set_notes(db, actor, parse_ip(ip), data.notes)
