"""Detection rules. Everyone may read; only admins may change or backtest them."""

from uuid import UUID

from fastapi import APIRouter, Request

from app.core.deps import AdminActor, AnyActor, DbSession
from app.core.ratelimit import limiter
from app.schemas.platform import BacktestIn, BacktestOut, RuleOut, RuleUpdate
from app.services import rules as service

router = APIRouter(prefix="/rules", tags=["rules"])


@router.get("")
async def list_rules(_: AnyActor, db: DbSession) -> list[RuleOut]:
    return await service.list_rules(db)


@router.patch("/{rule_id}")
async def update_rule(rule_id: UUID, data: RuleUpdate, actor: AdminActor, db: DbSession) -> RuleOut:
    return await service.update_rule(db, actor, rule_id, data)


@router.post("/{rule_id}/backtest")
@limiter.limit("20/minute")
async def backtest(
    request: Request, rule_id: UUID, data: BacktestIn, _: AdminActor, db: DbSession
) -> BacktestOut:
    """Replay stored events with the proposed settings. Nothing is written."""
    return await service.backtest(db, rule_id, data.params, data.days)
