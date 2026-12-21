"""Sign in, sign out, refresh and the current user."""

from fastapi import APIRouter, Request, Response

from app.core import security
from app.core.deps import AnyActor, DbSession, SetupActor, mfa_setup_required, user_agent
from app.core.ratelimit import client_ip, limiter, login_limit, mfa_limit, password_limit
from app.db.models import User
from app.schemas.identity import LoginIn, LoginOut, MeOut, MfaLoginIn, PasswordChangeIn
from app.services import auth as service

router = APIRouter(prefix="/auth", tags=["auth"])


def _client(request: Request) -> service.Client:
    return service.Client(client_ip(request), user_agent(request))


def set_cookies(response: Response, tokens: service.Tokens) -> None:
    max_age = int(security.REFRESH_TTL.total_seconds())
    response.set_cookie(
        security.ACCESS_COOKIE,
        tokens.access,
        max_age=int(security.ACCESS_TTL.total_seconds()),
        httponly=True,
        secure=True,
        samesite="strict",
    )
    # Readable by our own script on purpose: it is echoed in the X-CSRF-Token header.
    response.set_cookie(
        security.CSRF_COOKIE, tokens.csrf, max_age=max_age, secure=True, samesite="strict"
    )
    if tokens.refresh:
        response.set_cookie(
            security.REFRESH_COOKIE,
            tokens.refresh,
            max_age=max_age,
            path=security.REFRESH_PATH,
            httponly=True,
            secure=True,
            samesite="strict",
        )


def clear_cookies(response: Response) -> None:
    for name, path in (
        (security.ACCESS_COOKIE, "/"),
        (security.CSRF_COOKIE, "/"),
        (security.REFRESH_COOKIE, security.REFRESH_PATH),
    ):
        response.delete_cookie(name, path=path, secure=True, samesite="strict")


def me(user: User) -> MeOut:
    out = MeOut.model_validate(user)
    out.mfa_setup_required = mfa_setup_required(user)
    return out


@router.post("/login")
@limiter.limit(login_limit)
async def login(request: Request, response: Response, data: LoginIn, db: DbSession) -> LoginOut:
    """Check the password. Accounts with two-factor get a short-lived token for `/auth/mfa`."""
    client = _client(request)
    user = await service.check_password(db, data.username, data.password, client)
    if user.mfa_enabled:
        token = security.create_mfa_token(user.id)
        await db.commit()
        return LoginOut(status="mfa_required", mfa_token=token)
    set_cookies(response, await service.start_session(db, user, client))
    return LoginOut(status="ok", user=me(user))


@router.post("/mfa")
@limiter.limit(mfa_limit)
async def login_mfa(
    request: Request, response: Response, data: MfaLoginIn, db: DbSession
) -> LoginOut:
    """Second step of the login for accounts with two-factor authentication."""
    client = _client(request)
    user = await service.check_mfa_login(db, data.mfa_token, data.code, client)
    set_cookies(response, await service.start_session(db, user, client))
    return LoginOut(status="ok", user=me(user))


@router.post("/refresh", status_code=204)
async def refresh(request: Request, response: Response, db: DbSession) -> None:
    tokens = await service.rotate(
        db,
        request.cookies.get(security.REFRESH_COOKIE, ""),
        request.cookies.get(security.CSRF_COOKIE),
        request.headers.get(security.CSRF_HEADER),
        _client(request),
    )
    set_cookies(response, tokens)


@router.post("/logout", status_code=204)
async def logout(actor: SetupActor, response: Response, db: DbSession) -> None:
    await service.logout(db, actor)
    clear_cookies(response)


@router.get("/me")
async def current_user(actor: SetupActor) -> MeOut:
    return me(actor.user)


@router.post("/password", status_code=204)
@limiter.limit(password_limit)
async def change_password(
    request: Request, data: PasswordChangeIn, actor: AnyActor, db: DbSession
) -> None:
    """Change your own password. Every other session of yours is signed out."""
    await service.change_password(db, actor, data.current_password, data.new_password)
