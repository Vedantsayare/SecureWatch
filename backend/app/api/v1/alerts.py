"""Alerts: list, inspect, triage."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query

from app.core.deps import AnyActor, DbSession
from app.db.models.enums import AlertStatus, Severity
from app.schemas.alerts import AlertDetail, AlertOut, AssignIn, NoteIn, NoteOut, StatusIn
from app.schemas.common import Page, SearchText, UserRef
from app.services import alerts as service
from app.services.iputil import parse_ip

router = APIRouter(prefix="/alerts", tags=["alerts"])


class AlertPage(Page[AlertOut]):
    counts: dict[AlertStatus, int]


@router.get("")
async def list_alerts(
    actor: AnyActor,
    db: DbSession,
    q: Annotated[SearchText | None, Query()] = None,
    status: Annotated[list[AlertStatus] | None, Query()] = None,
    severity: Annotated[list[Severity] | None, Query()] = None,
    rule_key: Annotated[list[str] | None, Query(max_length=30)] = None,
    source_ip: Annotated[str | None, Query(max_length=50)] = None,
    assigned: Literal["me", "none"] | None = None,
    sort: Literal[
        "last_seen", "first_seen", "created_at", "severity", "event_count", "source_ip", "rule_key"
    ] = "last_seen",
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AlertPage:
    flt = service.AlertFilter(
        q=q or None,
        status=status or [],
        severity=severity or [],
        rule_key=rule_key or [],
        source_ip=parse_ip(source_ip) if source_ip else None,
        assigned=assigned,
    )
    rows, total, counts = await service.search(
        db, actor, flt, sort=sort, order=order, page=page, page_size=page_size
    )
    return AlertPage(
        items=[AlertOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        counts={AlertStatus(k): v for k, v in counts.items()},
    )


@router.get("/{alert_id}")
async def get_alert(alert_id: UUID, _: AnyActor, db: DbSession) -> AlertDetail:
    return await service.detail(db, alert_id)


@router.patch("/{alert_id}/status")
async def change_status(
    alert_id: UUID, data: StatusIn, actor: AnyActor, db: DbSession
) -> AlertDetail:
    """Closing an alert needs a reason."""
    await service.change_status(db, actor, alert_id, data.status, data.reason)
    return await service.detail(db, alert_id)


@router.patch("/{alert_id}/assign")
async def assign(alert_id: UUID, data: AssignIn, actor: AnyActor, db: DbSession) -> AlertDetail:
    await service.assign(db, actor, alert_id, data.user_id)
    return await service.detail(db, alert_id)


@router.post("/{alert_id}/notes", status_code=201)
async def add_note(alert_id: UUID, data: NoteIn, actor: AnyActor, db: DbSession) -> NoteOut:
    note = await service.add_note(db, actor, alert_id, data.body)
    author = UserRef.model_validate(actor.user)
    return NoteOut(id=note.id, body=note.body, created_at=note.created_at, author=author)
