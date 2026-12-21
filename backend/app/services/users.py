"""User administration."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.deps import Actor
from app.core.errors import AppError, not_found
from app.db.models import User
from app.db.models.enums import Role
from app.schemas.identity import UserCreate, UserUpdate
from app.services import audit
from app.services.auth import clear_mfa, ensure_password_ok, revoke_user_sessions

AUDITED = ("email", "full_name", "role", "is_active")


async def list_users(db: AsyncSession, q: str | None = None) -> list[User]:
    query = select(User).order_by(User.is_active.desc(), User.username)
    if q:
        query = query.where(
            or_(
                User.username.icontains(q, autoescape=True),
                User.full_name.icontains(q, autoescape=True),
                User.email.icontains(q, autoescape=True),
            )
        )
    return list(await db.scalars(query))


async def get_user(db: AsyncSession, user_id: uuid.UUID) -> User:
    user = await db.get(User, user_id, with_for_update=True)
    if user is None:
        raise not_found("User")
    return user


async def _ensure_unique(
    db: AsyncSession, username: str | None, email: str | None, exclude: uuid.UUID | None = None
) -> None:
    query = select(User.username).where(
        or_(User.username == username, func.lower(User.email) == (email or "").lower())
    )
    if exclude:
        query = query.where(User.id != exclude)
    if await db.scalar(query.limit(1)):
        raise AppError(409, "duplicate", "That username or email is already in use.")


async def add_user(db: AsyncSession, data: UserCreate) -> User:
    """Validate and insert, without auditing or committing (shared with the CLI)."""
    ensure_password_ok(data.password, data.username)
    await _ensure_unique(db, data.username, data.email)
    user = User(
        username=data.username,
        email=data.email,
        full_name=data.full_name,
        role=data.role,
        password_hash=security.hash_password(data.password),
    )
    db.add(user)
    await db.flush()
    return user


async def create_user(db: AsyncSession, actor: Actor, data: UserCreate) -> User:
    user = await add_user(db, data)
    details = {"username": user.username, "role": user.role, "email": user.email}
    audit.record(db, "user.create", actor, target=("user", user.id), details=details)
    await db.commit()
    return user


async def _ensure_admin_remains(db: AsyncSession, excluding: uuid.UUID) -> None:
    query = select(func.count()).where(
        User.role == Role.admin, User.is_active.is_(True), User.id != excluding
    )
    if not await db.scalar(query):
        raise AppError(409, "last_admin", "At least one active admin must remain.")


async def update_user(db: AsyncSession, actor: Actor, user_id: uuid.UUID, data: UserUpdate) -> User:
    user = await get_user(db, user_id)
    before = {k: getattr(user, k) for k in AUDITED}
    patch = data.model_dump(include=set(AUDITED), exclude_none=True)
    losing_admin = user.role == Role.admin and (
        patch.get("role", Role.admin) != Role.admin or patch.get("is_active") is False
    )
    if losing_admin:
        if user.id == actor.id:
            raise AppError(409, "self_change", "You cannot remove your own admin access.")
        await _ensure_admin_remains(db, user.id)
    if "email" in patch:
        await _ensure_unique(db, None, patch["email"], exclude=user.id)
    for key, value in patch.items():
        setattr(user, key, value)
    details = audit.changes(before, {k: getattr(user, k) for k in AUDITED})
    if data.password is not None:
        ensure_password_ok(data.password, user.username)
        user.password_hash = security.hash_password(data.password)
        details["credentials_changed"] = True
    if data.reset_mfa and user.mfa_enabled:
        clear_mfa(user)
        details["mfa_reset"] = True
    if (
        data.password is not None
        or data.reset_mfa
        or details["after"].keys()
        & {
            "role",
            "is_active",
        }
    ):
        keep = actor.session_id if user.id == actor.id else None
        await revoke_user_sessions(db, user.id, keep=keep)
    action = "user.deactivate" if details["after"].get("is_active") is False else "user.update"
    audit.record(db, action, actor, target=("user", user.id), details=details)
    await db.commit()
    return user


async def unlock_user(db: AsyncSession, actor: Actor, user_id: uuid.UUID) -> User:
    user = await get_user(db, user_id)
    user.locked_until = None
    user.failed_login_count = 0
    audit.record(db, "user.unlock", actor, target=("user", user.id))
    await db.commit()
    return user
