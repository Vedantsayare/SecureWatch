"""Names of active colleagues, for the assignee picker. Nothing sensitive."""

from fastapi import APIRouter
from sqlalchemy import select

from app.core.deps import AnyActor, DbSession
from app.db.models import User
from app.schemas.common import UserRef

router = APIRouter(prefix="/people", tags=["users"])


@router.get("")
async def list_people(_: AnyActor, db: DbSession) -> list[UserRef]:
    query = select(User).where(User.is_active).order_by(User.username)
    return [UserRef.model_validate(u) for u in await db.scalars(query)]
