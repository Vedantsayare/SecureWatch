"""Search, read, update and export events."""

import csv
import io
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, Select, case, cast, func, or_, select, text
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Actor
from app.core.errors import AppError, not_found
from app.db.models import Alert, AlertEvent, Event, Sensor
from app.db.models.enums import SEVERITY_ORDER, EventType, Severity, TriageStatus
from app.schemas.events import EventDetail, EventUpdate, LinkedAlert
from app.services import audit

EXPORT_LIMIT = 50_000

severity_rank = case({s.value: i for i, s in enumerate(SEVERITY_ORDER)}, value=Event.severity)
SORTS: dict[str, Any] = {
    "occurred_at": Event.occurred_at,
    "severity": severity_rank,
    "event_type": Event.event_type,
    "source_ip": Event.source_ip,
    "username": Event.username,
}


@dataclass(slots=True)
class EventFilter:
    q: str | None = None
    severity: list[Severity] = field(default_factory=list)
    event_type: list[EventType] = field(default_factory=list)
    source_ip: str | None = None
    username: str | None = None
    since: datetime | None = None
    until: datetime | None = None
    triage_status: TriageStatus | None = None

    def clauses(self) -> list[ColumnElement[bool]]:
        out: list[ColumnElement[bool]] = []
        if self.q:
            out.append(
                or_(
                    Event.description.icontains(self.q, autoescape=True),
                    Event.endpoint.icontains(self.q, autoescape=True),
                )
            )
        if self.severity:
            out.append(Event.severity.in_(self.severity))
        if self.event_type:
            out.append(Event.event_type.in_(self.event_type))
        if self.source_ip:
            if "/" in self.source_ip:
                network = cast(self.source_ip, INET)
                out.append(Event.source_ip.op("<<=")(network))
            else:
                out.append(Event.source_ip == self.source_ip)
        if self.username:
            out.append(Event.username == self.username.lower())
        if self.since:
            out.append(Event.occurred_at >= self.since)
        if self.until:
            out.append(Event.occurred_at < self.until)
        if self.triage_status:
            out.append(Event.triage_status == self.triage_status)
        return out


def _ordered(query: Select[Any], sort: str, descending: bool) -> Select[Any]:
    column = SORTS[sort]
    if descending:
        return query.order_by(column.desc().nulls_last(), Event.id.desc())
    return query.order_by(column.asc().nulls_last(), Event.id.asc())


async def search(
    db: AsyncSession, flt: EventFilter, *, sort: str, order: str, page: int, page_size: int
) -> tuple[list[Event], int]:
    clauses = flt.clauses()
    total = await db.scalar(select(func.count()).select_from(Event).where(*clauses)) or 0
    query = _ordered(select(Event).where(*clauses), sort, order == "desc")
    rows = await db.scalars(query.limit(page_size).offset((page - 1) * page_size))
    return list(rows), total


async def detail(db: AsyncSession, event_id: int) -> EventDetail:
    event = await db.get(Event, event_id)
    if event is None:
        raise not_found("Event")
    out = EventDetail.model_validate(event)
    if event.sensor_id:
        out.sensor_name = await db.scalar(select(Sensor.name).where(Sensor.id == event.sensor_id))
    linked = await db.scalars(
        select(Alert)
        .join(AlertEvent, AlertEvent.alert_id == Alert.id)
        .where(AlertEvent.event_id == event_id)
        .order_by(Alert.created_at.desc())
    )
    out.alerts = [LinkedAlert.model_validate(a) for a in linked]
    return out


async def update(db: AsyncSession, actor: Actor, event_id: int, data: EventUpdate) -> EventDetail:
    event = await db.get(Event, event_id, with_for_update=True)
    if event is None:
        raise not_found("Event")
    patch = data.model_dump(exclude_none=True)
    if not patch:
        raise AppError(422, "empty_update", "Nothing to change.")
    before = {k: getattr(event, k) for k in patch}
    for key, value in patch.items():
        setattr(event, key, value or None)
    diff = audit.changes(before, {k: getattr(event, k) for k in patch})
    if diff["after"]:
        audit.record(db, "event.update", actor, target=("event", event_id), details=diff)
    await db.commit()
    return await detail(db, event_id)


async def delete(db: AsyncSession, actor: Actor, event_id: int) -> None:
    event = await db.get(Event, event_id)
    if event is None:
        raise not_found("Event")
    summary = {
        "event_type": event.event_type,
        "source_ip": event.source_ip,
        "occurred_at": event.occurred_at.isoformat(),
        "description": event.description,
    }
    await db.delete(event)
    audit.record(db, "event.delete", actor, target=("event", event_id), details=summary)
    await db.commit()


def csv_safe(value: Any) -> Any:
    """Stop spreadsheets from running attacker-controlled text as a formula."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str) and value.lstrip(" ").startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


async def csv_rows(db: AsyncSession, query: Select[Any], columns: list[str]) -> AsyncIterator[str]:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    await db.execute(text("set local statement_timeout = '60s'"))
    result = await db.stream_scalars(query.execution_options(yield_per=500))
    async for row in result:
        writer.writerow([csv_safe(getattr(row, c)) for c in columns])
        if buffer.tell() > 32_000:
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate()
    yield buffer.getvalue()


EVENT_COLUMNS = [
    "id", "occurred_at", "source_ip", "event_type", "severity", "description", "username",
    "endpoint", "http_method", "status_code", "user_agent", "country_code", "triage_status",
    "analyst_notes",
]  # fmt: skip


def export_query(flt: EventFilter, sort: str, order: str) -> Select[Any]:
    return _ordered(select(Event).where(*flt.clauses()), sort, order == "desc").limit(EXPORT_LIMIT)
