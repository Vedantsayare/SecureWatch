"""Request dependencies: database session, current user, role checks, CSRF."""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core import security
from app.core.config import get_settings
from app.core.errors import AppError, forbidden
from app.core.ratelimit import client_ip
from app.db.base import utcnow
from app.db.models import Session, User
from app.db.models.enums import Role
from app.db.session import get_session

DbSession = Annotated[AsyncSession, Depends(get_session)]

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
LAST_SEEN_RESOLUTION = timedelta(minutes=1)


@dataclass(frozen=True, slots=True)
class Actor:
    """The signed-in user plus the request facts the audit trail needs."""

    user: User
    session_id: uuid.UUID
    ip: str
    user_agent: str

    @property
    def id(self) -> uuid.UUID:
        return self.user.id

    @property
    def is_admin(self) -> bool:
        return self.user.role == Role.admin


def user_agent(request: Request) -> str:
    return request.headers.get("user-agent", "")[:400]


def mfa_setup_required(user: User) -> bool:
    return get_settings().require_admin_mfa and user.role == Role.admin and not user.mfa_enabled


def unauthenticated() -> AppError:
    return AppError(401, "unauthenticated", "Your session has ended. Sign in again.")


async def load_session(db: AsyncSession, session_id: uuid.UUID) -> Session | None:
    """A live session of an active user, or None. The database is always the authority."""
    query = (
        select(Session)
        .options(joinedload(Session.user, innerjoin=True))
        .where(
            Session.id == session_id, Session.revoked_at.is_(None), Session.expires_at > utcnow()
        )
    )
    row = await db.scalar(query)
    return row if row is not None and row.user.is_active else None


async def get_actor_before_mfa(request: Request, db: DbSession) -> Actor:
    """Authenticate without insisting on MFA setup (used by the setup flow itself)."""
    session_id = security.read_access_token(request.cookies.get(security.ACCESS_COOKIE, ""))
    session = await load_session(db, session_id) if session_id else None
    if session is None:
        raise unauthenticated()
    if request.method not in SAFE_METHODS and not security.csrf_valid(
        session.id,
        request.cookies.get(security.CSRF_COOKIE),
        request.headers.get(security.CSRF_HEADER),
    ):
        raise AppError(403, "csrf", "This request could not be verified. Reload and try again.")
    now = utcnow()
    if now - session.last_seen_at > LAST_SEEN_RESOLUTION:
        await db.execute(update(Session).where(Session.id == session.id).values(last_seen_at=now))
        await db.commit()
    return Actor(session.user, session.id, client_ip(request), user_agent(request))


async def get_actor(actor: Annotated[Actor, Depends(get_actor_before_mfa)]) -> Actor:
    if mfa_setup_required(actor.user):
        raise AppError(403, "mfa_setup_required", "Set up two-factor authentication first.")
    return actor


def require_role(*roles: Role) -> Callable[[Actor], Awaitable[Actor]]:
    async def dependency(actor: Annotated[Actor, Depends(get_actor)]) -> Actor:
        if actor.user.role not in roles:
            raise forbidden()
        return actor

    return dependency


AnyActor = Annotated[Actor, Depends(require_role(Role.admin, Role.analyst))]
AdminActor = Annotated[Actor, Depends(require_role(Role.admin))]
SetupActor = Annotated[Actor, Depends(get_actor_before_mfa)]
