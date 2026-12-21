"""Follow a Caddy or Nginx JSON access log and ship security-relevant lines.

    SECUREWATCH_API_KEY=... python securewatch_logtail.py --file /var/log/caddy/access.log \
        --url https://watch.example.com

Only the Python standard library is needed. Rotation is handled for both rename and truncate.

Nginx needs a JSON format, for example:
    log_format securewatch escape=json '{"time":"$time_iso8601","remote_ip":"$remote_addr",'
        '"method":"$request_method","uri":"$request_uri","status":$status,'
        '"user_agent":"$http_user_agent"}';
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import deque
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote_plus

BATCH = 200
MAX_BUFFER = 20_000
BY_STATUS = {
    401: ("unauthorized_access", "Sign-in required for"),
    403: ("forbidden_access", "Refused access to"),
    404: ("not_found_enum", "Page not found:"),
    429: ("rate_limit_exceeded", "Request rate limit reached on"),
}
SIGNATURES = [
    ("sql_injection_attempt", r"'\s*(or|and)\s+['\d]|union\s+(all\s+)?select|;\s*drop\s+table"),
    ("xss_attempt", r"<\s*script|javascript:|\bon(error|load|mouseover)\s*="),
    ("path_traversal_attempt", r"(\.\.[/\\]){2,}|/etc/passwd|win\.ini"),
]
COMPILED = [(kind, re.compile(pattern, re.I)) for kind, pattern in SIGNATURES]


def parse_time(value: Any) -> str:
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo:
                return parsed.isoformat()
        except ValueError:
            pass
    return datetime.now(timezone.utc).isoformat()


def to_event(line: str) -> dict[str, Any] | None:
    """Translate one log line, or return None when it is not interesting."""
    try:
        entry = json.loads(line)
        request = entry.get("request", entry)
        status = int(entry["status"])
        uri = str(request["uri"])
        ip = str(request.get("client_ip") or request["remote_ip"])
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    agent = entry.get("user_agent")
    if agent is None:
        agent = ((request.get("headers") or {}).get("User-Agent") or [""])[0]
    decoded = unquote_plus(uri).replace("\x00", "")
    kind = next((k for k, pattern in COMPILED if pattern.search(decoded)), None)
    if kind:
        text = f"{kind.replace('_', ' ').capitalize()}: {decoded}"
    elif status in BY_STATUS:
        kind, prefix = BY_STATUS[status]
        text = f"{prefix} {decoded.partition('?')[0]}"
    else:
        return None
    return {
        "occurred_at": parse_time(entry.get("ts", entry.get("time"))),
        "source_ip": ip,
        "event_type": kind,
        "description": text[:1000],
        "endpoint": decoded[:1000],
        "http_method": str(request.get("method", ""))[:10] or None,
        "status_code": status,
        "user_agent": str(agent)[:400] or None,
    }


def follow(path: Path, from_start: bool = False) -> Iterator[str | None]:
    """Yield complete lines for ever, and None whenever there is nothing new."""
    handle = None
    partial = ""
    while True:
        if handle is None:
            try:
                handle = path.open(encoding="utf-8", errors="replace")
            except FileNotFoundError:
                yield None
                continue
            if not from_start:
                handle.seek(0, os.SEEK_END)
            from_start = True  # whatever replaces this file is read completely
        chunk = handle.readline()
        if chunk:
            partial += chunk
            if partial.endswith("\n"):
                yield partial
                partial = ""
            continue
        try:
            current = path.stat()
            opened = os.fstat(handle.fileno())
            rotated = current.st_ino != opened.st_ino or current.st_size < handle.tell()
        except FileNotFoundError:
            rotated = True
        if rotated:
            handle.close()
            handle = None
            partial = ""  # an unfinished line in the old file will never be finished
        yield None


def post(url: str, api_key: str, events: list[dict[str, Any]]) -> bool:
    """Send a batch. False means it should be tried again."""
    request = urllib.request.Request(
        f"{url.rstrip('/')}/api/v1/ingest/events",
        data=json.dumps({"events": events}).encode(),
        headers={"Content-Type": "application/json", "X-API-Key": api_key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10):
            return True
    except urllib.error.HTTPError as exc:
        print(f"SecureWatch answered {exc.code}", file=sys.stderr)
        return exc.code != 429 and exc.code < 500
    except OSError as exc:
        print(f"SecureWatch not reachable: {type(exc).__name__}", file=sys.stderr)
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Ship access-log events to SecureWatch")
    parser.add_argument("--file", required=True, type=Path)
    parser.add_argument("--url", required=True)
    parser.add_argument("--from-start", action="store_true", help="read the existing file first")
    args = parser.parse_args()
    api_key = os.environ.get("SECUREWATCH_API_KEY", "")
    if not api_key:
        sys.exit("Set SECUREWATCH_API_KEY.")
    if not args.url.startswith(("https://", "http://")):
        sys.exit("--url must start with https:// or http://")
    buffer: deque[dict[str, Any]] = deque(maxlen=MAX_BUFFER)
    delay = 0.5
    for line in follow(args.file, args.from_start):
        if line is not None:
            event = to_event(line)
            if event:
                buffer.append(event)
            if len(buffer) < BATCH:
                continue
        while buffer:
            batch = list(buffer)[:BATCH]
            if not post(args.url, api_key, batch):
                delay = min(delay * 2, 30)
                break
            delay = 0.5
            for _ in batch:
                buffer.popleft()
        time.sleep(delay)


if __name__ == "__main__":
    main()
