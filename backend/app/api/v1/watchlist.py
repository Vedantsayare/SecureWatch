"""Watched addresses."""

from fastapi import APIRouter

from app.core.deps import AnyActor, DbSession
from app.schemas.platform import IpOut, WatchIn
from app.services import addresses as service
from app.services.iputil import parse_ip

router = APIRouter(prefix="/watchlist", tags=["watchlist"])


@router.get("")
async def list_watchlist(_: AnyActor, db: DbSession) -> list[IpOut]:
    return [IpOut.model_validate(r) for r in await service.watchlist(db)]


@router.post("", status_code=201)
async def add_to_watchlist(data: WatchIn, actor: AnyActor, db: DbSession) -> IpOut:
    """Watch an address, or change an existing entry."""
    return IpOut.model_validate(await service.watch(db, actor, data))


@router.delete("/{ip}", status_code=204)
async def remove_from_watchlist(ip: str, actor: AnyActor, db: DbSession) -> None:
    await service.unwatch(db, actor, parse_ip(ip))
