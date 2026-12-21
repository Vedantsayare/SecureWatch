"""Sensor registration (admin only)."""

from uuid import UUID

from fastapi import APIRouter

from app.core.deps import AdminActor, DbSession
from app.schemas.events import SensorCreate, SensorCreated, SensorOut
from app.services import sensors as service

router = APIRouter(prefix="/sensors", tags=["sensors"])


@router.get("")
async def list_sensors(_: AdminActor, db: DbSession) -> list[SensorOut]:
    return await service.list_sensors(db)


@router.post("", status_code=201)
async def create_sensor(data: SensorCreate, actor: AdminActor, db: DbSession) -> SensorCreated:
    """The API key is in this response and nowhere else."""
    sensor, key = await service.create_sensor(db, actor, data.name, data.kind)
    return SensorCreated(**SensorOut.model_validate(sensor).model_dump(), api_key=key)


@router.delete("/{sensor_id}", status_code=204)
async def revoke_sensor(sensor_id: UUID, actor: AdminActor, db: DbSession) -> None:
    await service.revoke_sensor(db, actor, sensor_id)
