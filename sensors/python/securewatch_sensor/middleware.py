"""ASGI middleware: reports refused, missing, throttled and hostile-looking requests."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any
from urllib.parse import unquote_plus

from securewatch_sensor.client import SecureWatchClient

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
App = Callable[[Scope, Receive, Send], Awaitable[None]]

BY_STATUS = {
    401: ("unauthorized_access", "Sign-in required for {path}"),
    403: ("forbidden_access", "Refused access to {path}"),
    404: ("not_found_enum", "Page not found: {path}"),
    429: ("rate_limit_exceeded", "Request rate limit reached on {path}"),
}
SIGNATURES = [
    (
        "sql_injection_attempt",
        "SQL injection",
        re.compile(
            r"'\s*(or|and)\s+['\d]|union\s+(all\s+)?select|;\s*drop\s+table|sleep\(\d", re.I
        ),
    ),
    (
        "xss_attempt",
        "Script injection",
        re.compile(r"<\s*script|javascript:|\bon(error|load|mouseover)\s*=", re.I),
    ),
    (
        "path_traversal_attempt",
        "Path traversal",
        re.compile(r"(\.\.[/\\]){2,}|/etc/passwd|win\.ini", re.I),
    ),
]


class SecureWatchMiddleware:
    """Wrap the application. Requests are observed, never changed or delayed.

    `ip_header` names a header that a trusted proxy sets to the client address. Leave it
    empty when the application is reached directly, or clients could forge their address.
    """

    def __init__(
        self,
        app: App,
        client: SecureWatchClient,
        *,
        ip_header: str = "",
        ignore_paths: tuple[str, ...] = ("/healthz", "/favicon.ico"),
    ) -> None:
        self.app = app
        self.client = client
        self.ip_header = ip_header.lower().encode()
        self.ignore_paths = ignore_paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        self.client.start()
        if scope["type"] != "http" or scope["path"] in self.ignore_paths:
            await self.app(scope, receive, send)
            return
        status = 500

        async def watch(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, watch)
        finally:
            self._report(scope, status)

    def client_ip(self, scope: Scope) -> str:
        if self.ip_header:
            for name, value in scope["headers"]:
                if name == self.ip_header:
                    return str(value.decode("latin-1").split(",")[0].strip())
        return str((scope.get("client") or ("0.0.0.0",))[0])  # noqa: S104

    def _report(self, scope: Scope, status: int) -> None:
        query = scope.get("query_string", b"").decode("latin-1")
        path = scope["path"]
        decoded = f"{path}?{unquote_plus(query)}" if query else path
        fields = {
            "endpoint": decoded,
            "http_method": scope["method"][:10],
            "status_code": status,
            "user_agent": self._header(scope, b"user-agent"),
        }
        ip = self.client_ip(scope)
        for kind, label, pattern in SIGNATURES:
            if pattern.search(decoded):
                text = f"{label} in request: {decoded}"
                self.client.emit(kind, ip, text, raw={"query": query[:2000]}, **fields)
                return
        # A failed login answers 401 too; the application reports that one itself.
        if status in BY_STATUS and not scope.get("state", {}).get("securewatch_reported"):
            kind, text = BY_STATUS[status]
            self.client.emit(kind, ip, text.format(path=path), **fields)

    @staticmethod
    def _header(scope: Scope, wanted: bytes) -> str | None:
        for name, value in scope["headers"]:
            if name == wanted:
                return str(value.decode("latin-1"))
        return None
