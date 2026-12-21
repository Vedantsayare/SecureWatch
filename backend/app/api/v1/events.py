"""Events: search, inspect, triage, export."""

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import StreamingResponse

from app.core.deps import AdminActor, AnyActor, DbSession
from app.core.errors import AppError
from app.db.models.enums import EventType, Severity, TriageStatus
from app.schemas.common import AwareDatetime, Page, SearchText
from app.schemas.events import EventDetail, EventOut, EventUpdate
from app.services import audit
from app.services import events as service
from app.services.iputil import parse_ip_or_network

router = APIRouter(prefix="/events", tags=["events"])

EventId = Annotated[int, Path(ge=1, le=2**63 - 1)]
SortKey = Literal["occurred_at", "severity", "event_type", "source_ip", "username"]
Order = Literal["asc", "desc"]


def event_filter(
    q: Annotated[SearchText | None, Query()] = None,
    severity: Annotated[list[Severity] | None, Query()] = None,
    event_type: Annotated[list[EventType] | None, Query()] = None,
    source_ip: Annotated[
        str | None, Query(max_length=50, description="Address or CIDR range")
    ] = None,
    username: Annotated[SearchText | None, Query()] = None,
    from_: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    to: Annotated[AwareDatetime | None, Query()] = None,
    triage_status: TriageStatus | None = None,
) -> service.EventFilter:
    if source_ip:
        source_ip = parse_ip_or_network(source_ip)
    if from_ and to and from_ > to:
        raise AppError(422, "bad_range", "The start of the range is after its end.")
    return service.EventFilter(
        q=q or None,
        severity=severity or [],
        event_type=event_type or [],
        source_ip=source_ip,
        username=username or None,
        since=from_,
        until=to,
        triage_status=triage_status,
    )


Filter = Annotated[service.EventFilter, Depends(event_filter)]


@router.get("")
async def list_events(
    _: AnyActor,
    db: DbSession,
    flt: Filter,
    sort: SortKey = "occurred_at",
    order: Order = "desc",
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> Page[EventOut]:
    rows, total = await service.search(
        db, flt, sort=sort, order=order, page=page, page_size=page_size
    )
    items = [EventOut.model_validate(r) for r in rows]
    return Page(items=items, total=total, page=page, page_size=page_size)


def _plain(value: Any) -> Any:
    return value.isoformat() if isinstance(value, datetime) else value


@router.get("/export.csv")
async def export_events(
    actor: AnyActor,
    db: DbSession,
    flt: Filter,
    sort: SortKey = "occurred_at",
    order: Order = "desc",
) -> StreamingResponse:
    """The current filter as CSV, up to 50,000 rows."""
    used = {k: _plain(getattr(flt, k)) for k in flt.__slots__ if getattr(flt, k)}
    audit.record(db, "export.events", actor, details={"filter": used})
    await db.commit()
    query = service.export_query(flt, sort, order)
    return StreamingResponse(
        service.csv_rows(db, query, service.EVENT_COLUMNS),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="securewatch-events.csv"'},
    )


@router.get("/{event_id}")
async def get_event(event_id: EventId, _: AnyActor, db: DbSession) -> EventDetail:
    return await service.detail(db, event_id)


@router.patch("/{event_id}")
async def update_event(
    event_id: EventId, data: EventUpdate, actor: AnyActor, db: DbSession
) -> EventDetail:
    return await service.update(db, actor, event_id, data)


@router.delete("/{event_id}", status_code=204)
async def delete_event(event_id: EventId, actor: AdminActor, db: DbSession) -> None:
    await service.delete(db, actor, event_id)
