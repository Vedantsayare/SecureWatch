"""PostgreSQL LISTEN with automatic reconnect."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

import psycopg
from psycopg import sql

from app.core.config import get_settings

log = logging.getLogger("securewatch.pubsub")

Handler = Callable[[str, str], Awaitable[None]]


async def listen(
    channels: list[str], handler: Handler, on_connect: Callable[[], Awaitable[None]] | None = None
) -> None:
    """Call `handler(channel, payload)` for every notification until cancelled.

    Notifications sent while disconnected are lost, so callers must be able to catch up
    from the database; `on_connect` runs after every (re)connection for that purpose.
    """
    dsn = get_settings().database_url.get_secret_value().replace("+psycopg", "", 1)
    delay = 0.5
    while True:
        try:
            async with await psycopg.AsyncConnection.connect(dsn, autocommit=True) as conn:
                for channel in channels:
                    await conn.execute(sql.SQL("listen {}").format(sql.Identifier(channel)))
                delay = 0.5
                if on_connect:
                    await on_connect()
                async for note in conn.notifies():
                    await handler(note.channel, note.payload)
        except psycopg.Error as exc:
            log.warning("listen connection lost", extra={"error": type(exc).__name__})
        await asyncio.sleep(delay)
        delay = min(delay * 2, 10)
