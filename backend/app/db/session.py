"""Async engine, session factory and the transactional stream outbox."""

import json
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import event as sa_event
from sqlalchemy import insert, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session as SyncSession

from app.core.config import get_settings
from app.db.models import StreamMessage

# Advisory locks held from insert to commit. They make identity values become visible in
# order, so a reader that remembers "the last id I saw" can never skip a row.
EVENTS_LOCK = 727_001
STREAM_LOCK = 727_002

_engine: AsyncEngine | None = None
_factory: async_sessionmaker[AsyncSession] | None = None


def make_engine(url: str, pool_size: int = 10) -> AsyncEngine:
    return create_async_engine(
        url,
        pool_size=pool_size,
        max_overflow=pool_size,
        pool_pre_ping=True,
        native_inet_types=False,
    )


def get_engine() -> AsyncEngine:
    global _engine, _factory
    if _engine is None:
        settings = get_settings()
        _engine = make_engine(settings.database_url.get_secret_value(), settings.db_pool_size)
        _factory = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def session_factory() -> async_sessionmaker[AsyncSession]:
    get_engine()
    assert _factory is not None  # noqa: S101 - set together with the engine
    return _factory


async def dispose_engine() -> None:
    global _engine, _factory
    if _engine is not None:
        await _engine.dispose()
    _engine = _factory = None


async def get_session() -> AsyncIterator[AsyncSession]:
    async with session_factory()() as session:
        yield session


def publish(session: AsyncSession, kind: str, payload: dict[str, Any]) -> None:
    """Queue a browser push that is written and announced if, and only if, we commit."""
    session.sync_session.info.setdefault("outbox", []).append((kind, payload))


@sa_event.listens_for(SyncSession, "before_commit")
def _flush_outbox(session: SyncSession) -> None:
    messages = session.info.pop("outbox", None)
    if not messages:
        return
    session.flush()
    session.execute(text("select pg_advisory_xact_lock(:k)"), {"k": STREAM_LOCK})
    ids = session.scalars(
        insert(StreamMessage).returning(StreamMessage.id),
        [{"kind": kind, "payload": payload} for kind, payload in messages],
    ).all()
    session.execute(text("select pg_notify('stream', :p)"), {"p": json.dumps([min(ids), max(ids)])})


@sa_event.listens_for(SyncSession, "after_rollback")
def _drop_outbox(session: SyncSession) -> None:
    session.info.pop("outbox", None)
