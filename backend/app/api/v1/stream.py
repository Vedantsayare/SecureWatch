"""Live updates over Server-Sent Events."""

from typing import Annotated

from fastapi import APIRouter, Header, Query
from sse_starlette import EventSourceResponse

from app.core.deps import AnyActor
from app.core.sse import Position, hub

router = APIRouter(tags=["stream"])


@router.get("/stream", response_class=EventSourceResponse)
async def stream(
    actor: AnyActor,
    last_event_id: Annotated[str | None, Header(max_length=40)] = None,
    since: Annotated[
        str | None, Query(max_length=40, description="Same as Last-Event-ID, for a new connection")
    ] = None,
) -> EventSourceResponse:
    """Messages: `alert.created`, `alert.updated`, `incident.updated`, `event.batch`, `stats`.

    `reset` asks the client to reload its data; `signed_out` means the session is over.
    """
    connection = hub.connect(actor.id, actor.session_id)
    return EventSourceResponse(
        hub.stream(connection, Position.parse(last_event_id or since)),
        ping=15,
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
