"""Structured JSON logs with redaction of anything secret-shaped."""

import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

SECRET_KEYS = re.compile(
    r"pass(word|wd)?|secret|token|api[-_]?key|authorization|cookie|otp|credential", re.I
)
SECRET_TEXT = [
    (re.compile(r"(?i)\b(bearer|basic)\s+[\w.~+/=-]+"), r"\1 [redacted]"),
    (re.compile(r"\bsw_[0-9a-f]{8}\.[\w-]+"), "[redacted-key]"),
    (re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+"), "[redacted-jwt]"),
    (re.compile(r"://([^:/@\s]+):[^@/\s]+@"), r"://\1:[redacted]@"),
    (
        re.compile(
            r"(?i)([\"']?\w*(?:password|secret|token|api[-_]?key|cookie)\w*[\"']?\s*[=:]\s*)"
            r"([\"']?)[^\s\"',;&}]+"
        ),
        r"\1\2[redacted]",
    ),
]
STANDARD = set(vars(logging.makeLogRecord({}))) | {
    "message",
    "asctime",
    "taskName",
    "color_message",
}


def redact_text(value: str) -> str:
    for pattern, replacement in SECRET_TEXT:
        value = pattern.sub(replacement, value)
    return value


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: "[redacted]" if SECRET_KEYS.search(str(k)) else redact(v) for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact(v) for v in value]
    return redact_text(value) if isinstance(value, str) else value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": redact_text(record.getMessage()),
        }
        if rid := request_id_var.get():
            entry["request_id"] = rid
        extra = {k: v for k, v in vars(record).items() if k not in STANDARD}
        entry.update(redact(extra))
        if record.exc_info:
            entry["exception"] = redact_text(self.formatException(record.exc_info))
        return json.dumps(entry, default=str)


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    for name in ("uvicorn", "uvicorn.error", "gunicorn.error"):
        logger = logging.getLogger(name)
        logger.handlers = []
        logger.propagate = True
    # Our middleware writes one richer line per request.
    access = logging.getLogger("uvicorn.access")
    access.handlers = []
    access.propagate = False
    for name in ("httpx", "httpcore", "alembic"):
        logging.getLogger(name).setLevel(logging.WARNING)
