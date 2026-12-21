"""Live updates: one database listener per worker, many browser connections."""

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sse_starlette.event import ServerSentEvent

from app.core.config import get_settings
from app.core.deps import load_session
from app.core.errors import AppError
from app.core.pubsub import listen
from app.db.base import utcnow
from app.db.models import Alert, Event, StreamMessage
from app.db.models.enums import ACTIVE_ALERT_STATUSES
from app.db.session import session_factory
from app.schemas.events import EventOut

log = logging.getLogger("securewatch.stream")

EVENT_FLUSH = 0.25
BATCH_LIMIT = 200
REPLAY_LIMIT = 500
STATS_EVERY = 5.0
QUEUE_SIZE = 500
SESSION_CHECK = 3


@dataclass(frozen=True, slots=True)
class Position:
    """What a browser has seen: the last pushed message and the last event."""

    message: int = 0
    event: int = 0

    def __str__(self) -> str:
        return f"{self.message}.{self.event}"

    @classmethod
    def parse(cls, value: str | None) -> "Position | None":
        message, dot, event = (value or "").partition(".")
        if not dot or not (message.isdecimal() and event.isdecimal()):
            return None
        if len(message) > 18 or len(event) > 18:
            return None
        return cls(int(message), int(event))


@dataclass(slots=True)
class Item:
    kind: str
    data: Any
    message_id: int = 0
    event_id: int = 0


@dataclass(eq=False, slots=True)
class Connection:
    user_id: uuid.UUID
    session_id: uuid.UUID
    queue: asyncio.Queue[Item] = field(default_factory=lambda: asyncio.Queue(QUEUE_SIZE))
    overflowed: bool = False


class Hub:
    """Reads new rows once and hands them to every connection of this worker."""

    def __init__(self) -> None:
        self.connections: set[Connection] = set()
        self.position = Position()
        self.dirty = asyncio.Event()
        self.tasks: list[asyncio.Task[None]] = []

    async def start(self) -> None:
        self.position = await self._head()
        self.tasks = [
            asyncio.create_task(listen(["stream", "events"], self._on_notify, self._on_connect)),
            asyncio.create_task(self._pump()),
            asyncio.create_task(self._stats_loop()),
        ]

    async def stop(self) -> None:
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        self.tasks = []

    async def _on_notify(self, channel: str, _: str) -> None:
        self.dirty.set()

    async def _on_connect(self) -> None:
        # Anything announced while we were disconnected is picked up from the tables.
        self.dirty.set()

    async def _head(self) -> Position:
        async with session_factory()() as db:
            message = await db.scalar(select(func.max(StreamMessage.id)))
            event = await db.scalar(select(func.max(Event.id)))
        return Position(message or 0, event or 0)

    # --- Fan-out ----------------------------------------------------------------

    async def _pump(self) -> None:
        while True:
            await self.dirty.wait()
            self.dirty.clear()
            try:
                items, self.position = await self._read_after(self.position)
                for item in items:
                    self.broadcast(item)
            except Exception:
                log.exception("live update failed")
                self.dirty.set()
                await asyncio.sleep(1)
            # Groups bursts of small batches into one push.
            await asyncio.sleep(EVENT_FLUSH)

    async def _read_after(self, pos: Position) -> tuple[list[Item], Position]:
        items: list[Item] = []
        message_id, event_id = pos.message, pos.event
        async with session_factory()() as db:
            events = list(
                await db.scalars(
                    select(Event)
                    .where(Event.id > event_id)
                    .order_by(Event.id.desc())
                    .limit(BATCH_LIMIT)
                )
            )
            if events:
                skipped = events[-1].id > event_id + 1 and len(events) == BATCH_LIMIT
                event_id = events[0].id
                rows = [EventOut.model_validate(e).model_dump(mode="json") for e in events]
                data = {"events": rows, "truncated": skipped}
                items.append(Item("event.batch", data, message_id, event_id))
            messages = await db.scalars(
                select(StreamMessage)
                .where(StreamMessage.id > message_id)
                .order_by(StreamMessage.id)
                .limit(REPLAY_LIMIT + 1)
            )
            for row in messages:
                message_id = row.id
                items.append(Item(row.kind, row.payload, message_id, event_id))
        return items, Position(message_id, event_id)

    def broadcast(self, item: Item) -> None:
        for connection in self.connections:
            try:
                connection.queue.put_nowait(item)
            except asyncio.QueueFull:
                # A browser this far behind is better off loading everything again.
                connection.overflowed = True

    async def _stats_loop(self) -> None:
        while True:
            await asyncio.sleep(STATS_EVERY)
            if self.connections:
                try:
                    self.broadcast(Item("stats", await self.stats()))
                except Exception:
                    log.exception("live stats failed")

    @staticmethod
    async def stats() -> dict[str, Any]:
        minute = utcnow() - timedelta(minutes=1)
        async with session_factory()() as db:
            events = await db.scalar(select(func.count()).where(Event.received_at > minute))
            active = await db.scalar(
                select(func.count()).where(Alert.status.in_(ACTIVE_ALERT_STATUSES))
            )
        return {"events_per_minute": events or 0, "open_alerts": active or 0}

    # --- One browser --------------------------------------------------------------

    def connect(self, user_id: uuid.UUID, session_id: uuid.UUID) -> Connection:
        mine = sum(1 for c in self.connections if c.user_id == user_id)
        if mine >= get_settings().sse_max_per_user:
            raise AppError(429, "too_many_streams", "Too many open tabs are receiving updates.")
        connection = Connection(user_id, session_id)
        self.connections.add(connection)
        return connection

    async def _backlog(self, resume: Position | None) -> tuple[list[Item], Position]:
        """Missed items, or a reset when there are too many to be worth replaying."""
        head = self.position
        if resume is None or resume.message > head.message or resume.event > head.event:
            return [Item("ready", {}, head.message, head.event)], head
        items, reached = await self._read_after(resume)
        if len(items) > REPLAY_LIMIT:
            return [Item("reset", {}, head.message, head.event)], head
        start = Item("ready", {}, resume.message, resume.event)
        return [start, *items], reached

    async def stream(
        self, connection: Connection, resume: Position | None
    ) -> AsyncIterator[ServerSentEvent]:
        """Everything for one browser. Ends when its session does."""
        try:
            items, sent = await self._backlog(resume)
            for item in items:
                yield render(item, sent if item.kind == "reset" else None)
            yield render(Item("stats", await self.stats()), sent)
            loop = asyncio.get_running_loop()
            checked = loop.time()
            while True:
                if connection.overflowed:
                    connection.overflowed = False
                    while not connection.queue.empty():
                        connection.queue.get_nowait()
                    sent = self.position
                    yield render(Item("reset", {}), sent)
                try:
                    item = await asyncio.wait_for(connection.queue.get(), SESSION_CHECK)
                    fresh = _is_new(item, sent)
                    if fresh:
                        sent = Position(
                            max(sent.message, item.message_id), max(sent.event, item.event_id)
                        )
                        yield render(item, sent)
                except TimeoutError:
                    pass
                if loop.time() - checked >= SESSION_CHECK:
                    checked = loop.time()
                    async with session_factory()() as db:
                        if await load_session(db, connection.session_id) is None:
                            yield render(Item("signed_out", {}), sent)
                            return
        finally:
            self.connections.discard(connection)


def _is_new(item: Item, sent: Position) -> bool:
    if item.kind == "stats":
        return True
    if item.kind == "event.batch":
        return item.event_id > sent.event
    return item.message_id > sent.message


def render(item: Item, position: Position | None = None) -> ServerSentEvent:
    where = position or Position(item.message_id, item.event_id)
    return ServerSentEvent(
        data=json.dumps(item.data, separators=(",", ":")), event=item.kind, id=str(where)
    )


hub = Hub()
