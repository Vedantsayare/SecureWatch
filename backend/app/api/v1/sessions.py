"""Active sessions of the signed-in user."""

from uuid import UUID

from fastapi import APIRouter

from app.core.deps import AnyActor, DbSession
from app.schemas.identity import SessionOut
from app.services import auth as service

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.get("")
async def list_sessions(actor: AnyActor, db: DbSession) -> list[SessionOut]:
    rows = [SessionOut.model_validate(s) for s in await service.list_sessions(db, actor.id)]
    for row in rows:
        row.current = row.id == actor.session_id
    return rows


@router.delete("/{session_id}", status_code=204)
async def revoke_session(session_id: UUID, actor: AnyActor, db: DbSession) -> None:
    await service.revoke_session(db, actor, session_id)
