"""Request rate limits. Counters live in each worker's memory (see docs/architecture.md)."""

from slowapi import Limiter
from starlette.requests import Request

from app.core.config import get_settings


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "0.0.0.0"  # noqa: S104 - a placeholder


def sensor_key(request: Request) -> str:
    """Limit by sensor, identified by the public key prefix; fall back to the address."""
    prefix = request.headers.get("x-api-key", "").partition(".")[0][:16]
    return f"{prefix}|{client_ip(request)}"


def login_limit() -> str:
    return get_settings().login_rate_limit


def mfa_limit() -> str:
    return get_settings().mfa_rate_limit


def password_limit() -> str:
    return get_settings().password_rate_limit


def ingest_limit() -> str:
    return get_settings().ingest_rate_limit


limiter = Limiter(key_func=client_ip)
