"""Machine-to-machine event intake."""

from typing import Annotated

from fastapi import APIRouter, Header, Request

from app.core.deps import DbSession
from app.core.ratelimit import ingest_limit, limiter, sensor_key
from app.schemas.events import IngestIn, IngestOut
from app.services import ingest as service

router = APIRouter(prefix="/ingest", tags=["ingest"])


@router.post("/events", status_code=202)
@limiter.limit(ingest_limit, key_func=sensor_key)
async def ingest_events(
    request: Request,
    data: IngestIn,
    db: DbSession,
    x_api_key: Annotated[str, Header(max_length=200)] = "",
) -> IngestOut:
    """Accept up to 500 events. The whole batch is rejected if any event is invalid."""
    sensor = await service.authenticate_sensor(db, x_api_key)
    return await service.ingest(db, sensor, data.events)
