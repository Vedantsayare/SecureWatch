"""The detector process: python -m app.detector.main"""

import asyncio
import contextlib
import logging
import signal
import time

from sqlalchemy import update

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.pubsub import listen
from app.db.base import utcnow
from app.db.models import DetectorState
from app.db.session import dispose_engine, session_factory
from app.detector.engine import Engine, purge
from app.detector.notifier import Notifier
from app.services import settings as settings_service

log = logging.getLogger("securewatch.detector")

BATCH = 500
POLL_SECONDS = 1.0
SWEEP_SECONDS = 30
PURGE_SECONDS = 3600
HEALTH_PORT = 8001
STALLED_AFTER = 90


class Detector:
    def __init__(self) -> None:
        self.engine = Engine()
        self.notifier = Notifier()
        self.wake = asyncio.Event()
        self.reload = True
        self.stopping = asyncio.Event()
        self.last_loop = 0.0
        self.last_sweep = 0.0
        self.last_purge = 0.0

    async def on_notify(self, channel: str, _: str) -> None:
        if channel == "rules":
            self.reload = True
        self.wake.set()

    async def on_connect(self) -> None:
        self.reload = True
        self.wake.set()

    async def step(self) -> None:
        """Everything that is due right now."""
        if self.reload:
            self.reload = False
            async with session_factory()() as db:
                await self.engine.load(db)
                await db.commit()
        while not self.stopping.is_set():
            async with session_factory()() as db:
                count, raised = await self.engine.run_batch(db, BATCH)
            await self.notifier.handle(raised)
            self.last_loop = time.monotonic()
            if count < BATCH:
                break
        now = time.monotonic()
        if now - self.last_sweep >= SWEEP_SECONDS:
            self.last_sweep = now
            async with session_factory()() as db:
                await db.execute(update(DetectorState).values(heartbeat_at=utcnow()))
                raised = await self.engine.sweep(db)
                await db.commit()
            await self.notifier.handle(raised)
            await self.notifier.flush()
        if now - self.last_purge >= PURGE_SECONDS:
            self.last_purge = now
            async with session_factory()() as db:
                days = (await settings_service.get_all(db))["retention_days"]
                log.info("purged old events", extra={"count": await purge(db, days, utcnow())})

    async def run(self) -> None:
        listener = asyncio.create_task(listen(["events", "rules"], self.on_notify, self.on_connect))
        health = await asyncio.start_server(self.health, "0.0.0.0", HEALTH_PORT)  # noqa: S104
        log.info("detector started")
        try:
            while not self.stopping.is_set():
                try:
                    await self.step()
                except Exception:
                    # Windows may be ahead of the database now; rebuild them.
                    log.exception("detection step failed, retrying")
                    self.reload = True
                    await asyncio.sleep(1)
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self.wake.wait(), POLL_SECONDS)
                self.wake.clear()
        finally:
            listener.cancel()
            health.close()
            await self.notifier.drain()
            await dispose_engine()
            log.info("detector stopped")

    @property
    def ready(self) -> bool:
        return self.last_loop > 0 and time.monotonic() - self.last_loop < STALLED_AFTER

    async def health(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Just enough HTTP for /healthz and /readyz."""
        with contextlib.suppress(Exception):
            line = await asyncio.wait_for(reader.readline(), 5)
            path = line.split(b" ")[1] if line.count(b" ") >= 2 else b""
            ok = path == b"/healthz" or (path == b"/readyz" and self.ready)
            head, body = ("200 OK", b"ok") if ok else ("503 Service Unavailable", b"not ready")
            writer.write(
                f"HTTP/1.1 {head}\r\nContent-Type: text/plain\r\n"
                f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
                + body
            )
            await writer.drain()
        writer.close()


async def main() -> None:
    get_settings()
    configure_logging()
    detector = Detector()

    def stop() -> None:
        detector.stopping.set()
        detector.wake.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop)
    await detector.run()


if __name__ == "__main__":
    asyncio.run(main())
