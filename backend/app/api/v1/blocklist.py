"""Blocklist feed for firewalls."""

import hmac
from typing import Annotated

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import PlainTextResponse

from app.core.config import get_settings, is_placeholder
from app.core.deps import DbSession
from app.core.errors import AppError
from app.core.ratelimit import limiter
from app.services import addresses

router = APIRouter(tags=["watchlist"])


@router.get("/blocklist.txt", response_class=PlainTextResponse)
@limiter.limit("60/minute")
async def blocklist(
    request: Request,
    db: DbSession,
    authorization: Annotated[str, Header(max_length=300)] = "",
    token: Annotated[
        str, Query(max_length=300, description="For devices that cannot send a header")
    ] = "",
) -> PlainTextResponse:
    """Blocked addresses, one per line. Send the token as `Authorization: Bearer ...`."""
    expected = get_settings().blocklist_token.get_secret_value()
    given = authorization.removeprefix("Bearer ").strip() or token
    if is_placeholder(expected) or not hmac.compare_digest(given.encode(), expected.encode()):
        raise AppError(401, "invalid_token", "The blocklist token is missing or wrong.")
    return PlainTextResponse(await addresses.blocklist(db))
