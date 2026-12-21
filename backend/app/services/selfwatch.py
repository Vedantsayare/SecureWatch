"""SecureWatch watches itself: its own sign-ins and refused requests become events.

They go through the same pipeline as sensor events, so the rules apply to attacks on
SecureWatch too. Turn it off with SELF_MONITORING=false.
"""

import logging

from app.core.config import get_settings
from app.db.base import utcnow
from app.db.models.enums import EventType
from app.db.session import session_factory
from app.services import geoip
from app.services.ingest import DEFAULT_SEVERITY, insert_events

log = logging.getLogger("securewatch.selfwatch")

BY_STATUS = {
    401: EventType.unauthorized_access,
    403: EventType.forbidden_access,
    404: EventType.not_found_enum,
    429: EventType.rate_limit_exceeded,
}
# The interface asks these while signed out, or records them in more detail itself.
QUIET_PATHS = {
    "/api/v1/auth/me",
    "/api/v1/auth/refresh",
    "/api/v1/auth/login",
    "/api/v1/auth/mfa",
    "/api/v1/stream",
}
QUIET_CODES = {"mfa_setup_required"}


async def record(
    ip: str,
    event_type: EventType,
    description: str,
    *,
    username: str | None = None,
    endpoint: str | None = None,
    method: str | None = None,
    status: int | None = None,
    user_agent: str | None = None,
) -> None:
    """Store one event in its own transaction. Failing here must never break the request."""
    if not get_settings().self_monitoring:
        return
    now = utcnow()
    row = {
        "occurred_at": now,
        "received_at": now,
        "source_ip": ip,
        "event_type": event_type,
        "description": description[:1000],
        "severity": DEFAULT_SEVERITY[event_type],
        "username": username.lower()[:128] if username else None,
        "endpoint": endpoint[:1000] if endpoint else None,
        "http_method": method,
        "status_code": status,
        "user_agent": user_agent[:400] if user_agent else None,
        "country_code": geoip.country(ip),
        "sensor_id": None,
        "raw": {"source": "securewatch"},
    }
    try:
        async with session_factory()() as db:
            await insert_events(db, [row])
            await db.commit()
    except Exception:
        log.exception("could not record an event about SecureWatch itself")


async def refused(ip: str, method: str, path: str, status: int, code: str, user_agent: str) -> None:
    """A request SecureWatch answered with 401, 403, 404 or 429."""
    kind = BY_STATUS.get(status)
    if kind is None or path in QUIET_PATHS or code in QUIET_CODES:
        return
    await record(
        ip,
        kind,
        f"SecureWatch refused {method} {path} ({status})",
        endpoint=path,
        method=method,
        status=status,
        user_agent=user_agent,
    )
