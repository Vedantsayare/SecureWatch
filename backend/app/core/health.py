"""Liveness and readiness."""

from fastapi import APIRouter
from sqlalchemy import text

from app.core.deps import DbSession
from app.core.errors import AppError

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(db: DbSession) -> dict[str, str]:
    try:
        await db.execute(text("select 1"))
    except Exception as exc:
        raise AppError(503, "not_ready", "The database is not reachable.") from exc
    return {"status": "ready"}
