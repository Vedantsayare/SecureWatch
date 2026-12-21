"""Incidents: correlated alerts."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response

from app.core.deps import AnyActor, DbSession
from app.db.models.enums import IncidentStatus
from app.schemas.alerts import IncidentDetail, IncidentOut, IncidentUpdate
from app.schemas.common import Page, SearchText
from app.services import audit
from app.services import incidents as service
from app.services.iputil import parse_ip

router = APIRouter(prefix="/incidents", tags=["incidents"])


class IncidentPage(Page[IncidentOut]):
    counts: dict[IncidentStatus, int]


@router.get("")
async def list_incidents(
    _: AnyActor,
    db: DbSession,
    status: Annotated[list[IncidentStatus] | None, Query()] = None,
    q: Annotated[SearchText | None, Query()] = None,
    ip: Annotated[str | None, Query(max_length=50)] = None,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> IncidentPage:
    items, total, counts = await service.search(
        db,
        status=status or [],
        q=q or None,
        ip=parse_ip(ip) if ip else None,
        page=page,
        page_size=page_size,
    )
    return IncidentPage(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        counts={IncidentStatus(k): v for k, v in counts.items()},
    )


@router.get("/{incident_id}")
async def get_incident(incident_id: UUID, _: AnyActor, db: DbSession) -> IncidentDetail:
    return await service.detail(db, incident_id)


@router.get("/{incident_id}/report.md")
async def export_report(incident_id: UUID, actor: AnyActor, db: DbSession) -> Response:
    """The incident as a Markdown report."""
    body = service.report(await service.detail(db, incident_id))
    audit.record(db, "export.incident", actor, target=("incident", incident_id))
    await db.commit()
    name = f"incident-{str(incident_id)[:8]}.md"
    return Response(
        body,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.patch("/{incident_id}")
async def update_incident(
    incident_id: UUID, data: IncidentUpdate, actor: AnyActor, db: DbSession
) -> IncidentDetail:
    return await service.update(db, actor, incident_id, data)
