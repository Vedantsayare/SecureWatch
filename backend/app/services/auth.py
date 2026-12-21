"""Login, lockout, MFA, session rotation and revocation."""

import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.deps import Actor, load_session, unauthenticated
from app.core.errors import AppError, not_found
from app.core.passwords import password_problems
from app.db.base import utcnow
from app.db.models import Session, UnknownLogin, User
from app.db.models.enums import EventType
from app.services import audit, selfwatch

MAX_FAILURES = 5
LOCK_TIME = timedelta(minutes=15)
REUSE_GRACE = timedelta(seconds=10)


@dataclass(frozen=True, slots=True)
class Client:
    ip: str
    user_agent: str


@dataclass(frozen=True, slots=True)
class Tokens:
    access: str
    refresh: str | None  # None when a parallel tab already rotated the token
    csrf: str


def _login_error(locked: bool) -> AppError:
    if locked:
        return AppError(
            401, "login_locked", "Invalid username or password. If this keeps happening, try later."
        )
    return AppError(401, "login_failed", "Invalid username or password.")


def _audit_login(
    db: AsyncSession, client: Client, username: str, user: User | None, reason: str | None
) -> None:
    audit.write(
        db,
        "auth.login",
        actor_id=user.id if user else None,
        actor_username=username[:128],
        ip=client.ip,
        user_agent=client.user_agent,
        target=("user", user.id) if user else None,
        outcome="failure" if reason else "success",
        details={"reason": reason} if reason else None,
    )


async def _register_failure(db: AsyncSession, subject: User | UnknownLogin) -> bool:
    """Count a failure. Returns True when this one locked the account."""
    now = utcnow()
    if subject.locked_until and subject.locked_until <= now:
        subject.locked_until = None
        subject.failed_login_count = 0
    subject.failed_login_count += 1
    if subject.failed_login_count >= MAX_FAILURES:
        subject.locked_until = now + LOCK_TIME
        return True
    return False


async def _unknown_login(db: AsyncSession, username: str) -> UnknownLogin:
    key = security.digest(username)
    await db.execute(insert(UnknownLogin).values(name_hash=key).on_conflict_do_nothing())
    query = select(UnknownLogin).where(UnknownLogin.name_hash == key).with_for_update()
    return (await db.scalars(query)).one()


def _audit_lockout(db: AsyncSession, client: Client, username: str, user: User | None) -> None:
    audit.write(
        db,
        "auth.lockout",
        actor_id=user.id if user else None,
        actor_username=username[:128],
        ip=client.ip,
        user_agent=client.user_agent,
        target=("user", user.id) if user else None,
        outcome="failure",
        details={"minutes": LOCK_TIME.seconds // 60, "failures": MAX_FAILURES},
    )


async def check_password(db: AsyncSession, username: str, password: str, client: Client) -> User:
    """The password step. Known and unknown names behave identically, in time and in words."""
    user = await db.scalar(select(User).where(User.username == username).with_for_update())
    subject: User | UnknownLogin = user or await _unknown_login(db, username)
    locked = bool(subject.locked_until and subject.locked_until > utcnow())
    valid = security.verify_password(password, user.password_hash if user else None)

    if user is not None and valid and user.is_active and not locked:
        if security.needs_rehash(user.password_hash):
            user.password_hash = security.hash_password(password)
        return user

    just_locked = False
    if not locked:
        just_locked = await _register_failure(db, subject)
    reason = "locked" if locked else "inactive" if user and not user.is_active else "credentials"
    _audit_login(db, client, username, user, reason)
    if just_locked:
        _audit_lockout(db, client, username, user)
    await db.commit()
    note = " (account locked)" if locked or just_locked else ""
    await selfwatch.record(
        client.ip,
        EventType.login_failed,
        f"Failed sign-in to SecureWatch for {username[:128]}{note}",
        username=username,
        endpoint="/api/v1/auth/login",
        method="POST",
        status=401,
        user_agent=client.user_agent,
    )
    raise _login_error(locked or just_locked)


async def check_mfa_login(db: AsyncSession, mfa_token: str, code: str, client: Client) -> User:
    user_id = security.read_mfa_token(mfa_token)
    if user_id is None:
        raise AppError(401, "mfa_expired", "That took too long. Enter your password again.")
    user = await db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None or not user.is_active or not user.mfa_enabled or not user.mfa_secret_enc:
        raise _login_error(False)
    if user.locked_until and user.locked_until > utcnow():
        raise _login_error(True)
    if not accept_code(user, code):
        just_locked = await _register_failure(db, user)
        _audit_mfa_failure(db, client, user)
        if just_locked:
            _audit_lockout(db, client, user.username, user)
        await db.commit()
        await selfwatch.record(
            client.ip,
            EventType.mfa_failed,
            f"Wrong two-factor code for {user.username} on SecureWatch",
            username=user.username,
            endpoint="/api/v1/auth/mfa",
            method="POST",
            status=401,
            user_agent=client.user_agent,
        )
        if just_locked:
            raise _login_error(True)
        raise AppError(401, "mfa_failed", "That code is not right. Check the time on your device.")
    return user


def accept_code(user: User, code: str) -> bool:
    if not user.mfa_secret_enc:
        return False
    step = security.match_totp(security.decrypt(user.mfa_secret_enc), code, user.mfa_last_step)
    if step is None:
        return False
    user.mfa_last_step = step
    return True


def _audit_mfa_failure(db: AsyncSession, client: Client, user: User) -> None:
    audit.write(
        db,
        "auth.mfa_fail",
        actor_id=user.id,
        actor_username=user.username,
        ip=client.ip,
        user_agent=client.user_agent,
        target=("user", user.id),
        outcome="failure",
    )


async def start_session(db: AsyncSession, user: User, client: Client) -> Tokens:
    now = utcnow()
    session_id = uuid.uuid4()
    refresh = security.new_refresh_token(session_id)
    db.add(
        Session(
            id=session_id,
            user_id=user.id,
            refresh_token_hash=security.digest(refresh),
            user_agent=client.user_agent,
            ip=client.ip,
            last_seen_at=now,
            expires_at=now + security.REFRESH_TTL,
        )
    )
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    _audit_login(db, client, user.username, user, None)
    await db.commit()
    await selfwatch.record(
        client.ip,
        EventType.login_success,
        f"{user.username} signed in to SecureWatch",
        username=user.username,
        endpoint="/api/v1/auth/login",
        method="POST",
        status=200,
        user_agent=client.user_agent,
    )
    return Tokens(
        access=security.create_access_token(user.id, session_id),
        refresh=refresh,
        csrf=security.create_csrf_token(session_id),
    )


async def rotate(
    db: AsyncSession, token: str, csrf_cookie: str | None, csrf_header: str | None, client: Client
) -> Tokens:
    """Exchange a refresh token. Presenting an already used one revokes the session."""
    session_id = security.refresh_session_id(token)
    if session_id is None:
        raise unauthenticated()
    row = await db.scalar(select(Session).where(Session.id == session_id).with_for_update())
    session = await load_session(db, session_id)
    if row is None or session is None:
        raise unauthenticated()
    if not security.csrf_valid(session.id, csrf_cookie, csrf_header):
        raise AppError(403, "csrf", "This request could not be verified. Reload and try again.")

    now = utcnow()
    presented = security.digest(token)
    access = security.create_access_token(session.user_id, session.id)
    csrf = security.create_csrf_token(session.id)
    if presented == session.refresh_token_hash:
        fresh = security.new_refresh_token(session.id)
        session.previous_token_hash = session.refresh_token_hash
        session.refresh_token_hash = security.digest(fresh)
        session.rotated_at = now
        session.last_seen_at = now
        session.expires_at = now + security.REFRESH_TTL
        await db.commit()
        return Tokens(access, fresh, csrf)
    in_grace = session.rotated_at is not None and now - session.rotated_at <= REUSE_GRACE
    if presented == session.previous_token_hash and in_grace:
        # Two tabs refreshed at the same moment; the other one holds the new token.
        await db.commit()
        return Tokens(access, None, csrf)

    session.revoked_at = now
    audit.write(
        db,
        "session.revoke",
        actor_id=session.user_id,
        actor_username=session.user.username,
        ip=client.ip,
        user_agent=client.user_agent,
        target=("session", session.id),
        outcome="failure",
        details={"reason": "refresh token reuse"},
    )
    await db.commit()
    raise unauthenticated()


async def logout(db: AsyncSession, actor: Actor) -> None:
    await db.execute(
        update(Session).where(Session.id == actor.session_id).values(revoked_at=utcnow())
    )
    audit.record(db, "auth.logout", actor, target=("session", actor.session_id))
    await db.commit()


async def list_sessions(db: AsyncSession, user_id: uuid.UUID) -> list[Session]:
    query = (
        select(Session)
        .where(
            Session.user_id == user_id,
            Session.revoked_at.is_(None),
            Session.expires_at > utcnow(),
        )
        .order_by(Session.last_seen_at.desc())
    )
    return list(await db.scalars(query))


async def revoke_session(db: AsyncSession, actor: Actor, session_id: uuid.UUID) -> None:
    session = await db.scalar(
        select(Session).where(
            Session.id == session_id,
            Session.user_id == actor.id,
            Session.revoked_at.is_(None),
        )
    )
    if session is None:
        raise not_found("Session")
    session.revoked_at = utcnow()
    audit.record(db, "session.revoke", actor, target=("session", session_id))
    await db.commit()


async def revoke_user_sessions(
    db: AsyncSession, user_id: uuid.UUID, keep: uuid.UUID | None = None
) -> None:
    query = update(Session).where(Session.user_id == user_id, Session.revoked_at.is_(None))
    if keep is not None:
        query = query.where(Session.id != keep)
    await db.execute(query.values(revoked_at=utcnow()))


def ensure_password_ok(password: str, username: str) -> None:
    problems = password_problems(password, username)
    if problems:
        raise AppError(422, "weak_password", f"The password {', '.join(problems)}.")


async def change_password(db: AsyncSession, actor: Actor, current: str, new: str) -> None:
    user = await db.get_one(User, actor.id)
    if not security.verify_password(current, user.password_hash):
        audit.record(
            db,
            "user.update",
            actor,
            target=("user", user.id),
            outcome="failure",
            details={"change": "own sign-in", "reason": "current credentials rejected"},
        )
        await db.commit()
        raise AppError(400, "wrong_password", "Your current password is not right.")
    ensure_password_ok(new, user.username)
    if security.verify_password(new, user.password_hash):
        raise AppError(422, "weak_password", "The new password must differ from the current one.")
    user.password_hash = security.hash_password(new)
    await revoke_user_sessions(db, user.id, keep=actor.session_id)
    audit.record(
        db, "user.update", actor, target=("user", user.id), details={"change": "own sign-in"}
    )
    await db.commit()


# --- MFA set-up -------------------------------------------------------------


async def begin_mfa(db: AsyncSession, actor: Actor) -> tuple[str, str]:
    user = await db.get_one(User, actor.id)
    if user.mfa_enabled:
        raise AppError(409, "mfa_enabled", "Two-factor authentication is already on.")
    secret = security.new_totp_secret()
    user.mfa_secret_enc = security.encrypt(secret)
    user.mfa_last_step = None
    await db.commit()
    return secret, security.totp_uri(secret, user.username)


async def confirm_mfa(db: AsyncSession, actor: Actor, code: str) -> None:
    user = await db.scalar(select(User).where(User.id == actor.id).with_for_update())
    if user is None or user.mfa_enabled or not user.mfa_secret_enc:
        raise AppError(409, "mfa_not_started", "Start the two-factor set-up first.")
    if not accept_code(user, code):
        _audit_mfa_failure(db, Client(actor.ip, actor.user_agent), user)
        await db.commit()
        raise AppError(400, "mfa_failed", "That code is not right. Check the time on your device.")
    user.mfa_enabled = True
    audit.record(db, "auth.mfa_enable", actor, target=("user", user.id))
    await db.commit()


async def disable_mfa(db: AsyncSession, actor: Actor, password: str, code: str) -> None:
    user = await db.scalar(select(User).where(User.id == actor.id).with_for_update())
    if user is None or not user.mfa_enabled:
        raise AppError(409, "mfa_disabled", "Two-factor authentication is not on.")
    if not security.verify_password(password, user.password_hash) or not accept_code(user, code):
        _audit_mfa_failure(db, Client(actor.ip, actor.user_agent), user)
        await db.commit()
        raise AppError(400, "mfa_failed", "The password or the code is not right.")
    clear_mfa(user)
    audit.record(db, "auth.mfa_disable", actor, target=("user", user.id))
    await db.commit()


def clear_mfa(user: User) -> None:
    user.mfa_enabled = False
    user.mfa_secret_enc = None
    user.mfa_last_step = None
