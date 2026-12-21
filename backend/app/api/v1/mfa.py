"""Two-factor authentication for the signed-in user."""

from fastapi import APIRouter, Request

from app.core.deps import DbSession, SetupActor
from app.core.ratelimit import limiter, mfa_limit
from app.schemas.identity import CodeIn, MfaDisableIn, MfaSetupOut
from app.services import auth as service

router = APIRouter(prefix="/mfa", tags=["mfa"])


@router.post("/setup")
@limiter.limit(mfa_limit)
async def setup(request: Request, actor: SetupActor, db: DbSession) -> MfaSetupOut:
    """Create a secret. Two-factor stays off until `/mfa/verify` confirms a code."""
    secret, uri = await service.begin_mfa(db, actor)
    return MfaSetupOut(secret=secret, otpauth_uri=uri)


@router.post("/verify", status_code=204)
@limiter.limit(mfa_limit)
async def verify(request: Request, data: CodeIn, actor: SetupActor, db: DbSession) -> None:
    await service.confirm_mfa(db, actor, data.code)


@router.post("/disable", status_code=204)
@limiter.limit(mfa_limit)
async def disable(request: Request, data: MfaDisableIn, actor: SetupActor, db: DbSession) -> None:
    await service.disable_mfa(db, actor, data.password, data.code)
