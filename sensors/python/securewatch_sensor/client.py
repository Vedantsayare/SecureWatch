"""Buffers events in memory and ships them in the background.

Two promises to the host application: `emit` never waits and never raises, and when
SecureWatch is slow or down, events are dropped instead of memory growing without limit.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

log = logging.getLogger("securewatch_sensor")

LIMITS = {"description": 1000, "endpoint": 1000, "username": 128, "user_agent": 400}


class SecureWatchClient:
    def __init__(
        self,
        url: str,
        api_key: str | None = None,
        *,
        api_key_file: str | None = None,
        flush_interval: float = 0.5,
        batch_size: int = 100,
        max_buffer: int = 5000,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key and api_key_file:
            api_key = Path(api_key_file).read_text(encoding="utf-8").strip()
        if not api_key:
            raise ValueError("SecureWatchClient needs api_key or api_key_file")
        self._http = httpx.AsyncClient(
            base_url=url.rstrip("/"),
            headers={"X-API-Key": api_key},
            timeout=5,
            transport=transport,
        )
        self._interval = flush_interval
        self._batch_size = min(batch_size, 500)
        self._buffer: deque[dict[str, Any]] = deque(maxlen=max_buffer)
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self.dropped = 0

    def emit(self, event_type: str, source_ip: str, description: str, **fields: Any) -> None:
        """Queue one event. Safe to call from any request handler."""
        event = {
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "source_ip": source_ip,
            "description": description,
            **{k: v for k, v in fields.items() if v is not None},
        }
        for name, limit in LIMITS.items():
            if isinstance(event.get(name), str):
                event[name] = event[name].replace("\x00", "")[:limit]
        if len(self._buffer) == self._buffer.maxlen:
            self.dropped += 1  # deque discards the oldest entry
        self._buffer.append(event)
        self._wake.set()

    def login_failed(self, source_ip: str, username: str, **fields: Any) -> None:
        text = f"Failed sign-in for {username}"
        self.emit("login_failed", source_ip, text, username=username, **fields)

    def login_success(self, source_ip: str, username: str, **fields: Any) -> None:
        text = f"{username} signed in"
        self.emit("login_success", source_ip, text, username=username, **fields)

    def start(self) -> None:
        """Begin shipping. Needs a running event loop."""
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._run())

    async def close(self) -> None:
        """Send what is left, then stop."""
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        if self._buffer:
            await self._ship()
        await self._http.aclose()

    async def _run(self) -> None:
        delay = self._interval
        while True:
            await self._wake.wait()
            await asyncio.sleep(delay)
            self._wake.clear()
            healthy = True
            while self._buffer and healthy:
                healthy = await self._ship()
            delay = self._interval if healthy else min(delay * 2, 30)
            if self._buffer:
                self._wake.set()

    async def _ship(self) -> bool:
        batch = [self._buffer.popleft() for _ in range(min(self._batch_size, len(self._buffer)))]
        try:
            response = await self._http.post("/api/v1/ingest/events", json={"events": batch})
        except httpx.HTTPError as exc:
            log.warning("SecureWatch not reachable: %s", type(exc).__name__)
            self._put_back(batch)
            return False
        if response.status_code == 429 or response.status_code >= 500:
            self._put_back(batch)
            return False
        if response.status_code >= 400:
            # Retrying a rejected batch would fail for ever.
            self.dropped += len(batch)
            log.warning("SecureWatch rejected %d events: %s", len(batch), response.status_code)
        return True

    def _put_back(self, batch: list[dict[str, Any]]) -> None:
        room = (self._buffer.maxlen or 0) - len(self._buffer)
        self.dropped += max(len(batch) - room, 0)
        if room > 0:
            self._buffer.extendleft(reversed(batch[-room:]))
