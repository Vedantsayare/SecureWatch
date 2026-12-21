"""Collects every v1 router."""

from fastapi import APIRouter

from app.api.v1 import (
    alerts,
    audit,
    auth,
    blocklist,
    dashboard,
    events,
    incidents,
    ingest,
    ips,
    mfa,
    notifications,
    people,
    rules,
    sensors,
    sessions,
    settings,
    stream,
    users,
    views,
    watchlist,
)

api_router = APIRouter(prefix="/api/v1")
for module in (
    auth,
    mfa,
    sessions,
    ingest,
    stream,
    dashboard,
    events,
    alerts,
    incidents,
    ips,
    watchlist,
    blocklist,
    rules,
    notifications,
    sensors,
    users,
    people,
    audit,
    settings,
    views,
):
    api_router.include_router(module.router)
