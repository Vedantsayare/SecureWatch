"""Audit trail (admin only, read only)."""

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import Select, func, select

from app.core.deps import AdminActor, DbSession
from app.db.models import AuditLog
from app.schemas.common import AwareDatetime, Out, Page, SearchText
from app.services import audit
from app.services.events import EXPORT_LIMIT, csv_rows

router = APIRouter(prefix="/audit", tags=["audit"])

COLUMNS = [
    "id", "occurred_at", "actor_username", "action", "target_type", "target_id", "outcome",
    "source_ip", "user_agent", "details",
]  # fmt: skip


class AuditOut(Out):
    id: int
    occurred_at: datetime
    actor_id: UUID | None
    actor_username: str | None
    action: str
    target_type: str | None
    target_id: str | None
    source_ip: str | None
    user_agent: str | None
    outcome: str
    details: dict[str, Any] | None


def audit_query(
    actor: Annotated[SearchText | None, Query()] = None,
    action: Annotated[SearchText | None, Query(description="Exact action or a prefix")] = None,
    outcome: Literal["success", "failure"] | None = None,
    from_: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    to: Annotated[AwareDatetime | None, Query()] = None,
) -> Select[tuple[AuditLog]]:
    query = select(AuditLog)
    if actor:
        query = query.where(AuditLog.actor_username.icontains(actor, autoescape=True))
    if action:
        query = query.where(AuditLog.action.startswith(action, autoescape=True))
    if outcome:
        query = query.where(AuditLog.outcome == outcome)
    if from_:
        query = query.where(AuditLog.occurred_at >= from_)
    if to:
        query = query.where(AuditLog.occurred_at < to)
    return query


AuditQuery = Annotated[Select[tuple[AuditLog]], Depends(audit_query)]


@router.get("")
async def list_audit(
    _: AdminActor,
    db: DbSession,
    query: AuditQuery,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> Page[AuditOut]:
    total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await db.scalars(
        query.order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    items = [AuditOut.model_validate(r) for r in rows]
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.get("/export.csv")
async def export_audit(actor: AdminActor, db: DbSession, query: AuditQuery) -> StreamingResponse:
    audit.record(db, "export.audit", actor)
    await db.commit()
    return StreamingResponse(
        csv_rows(
            db,
            query.order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc()).limit(EXPORT_LIMIT),
            COLUMNS,
        ),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="securewatch-audit.csv"'},
    )
