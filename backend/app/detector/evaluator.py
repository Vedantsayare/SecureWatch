"""Runs rules over events, purely in memory. Shared by the live detector and backtests."""

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.db.models import Event
from app.detector.types import Ev, Finding, Rule
from app.detector.windows import Windows

BASELINE = timedelta(days=28)


@dataclass(slots=True)
class ActiveRule:
    rule: Rule
    params: dict[str, Any]


def to_ev(row: Event) -> Ev:
    return Ev(
        id=row.id,
        at=row.occurred_at,
        ip=str(row.source_ip),
        type=row.event_type,
        description=row.description,
        username=row.username,
        endpoint=row.endpoint,
        status=row.status_code,
        user_agent=row.user_agent,
        payload=json.dumps(row.raw) if row.raw else "",
    )


@dataclass(slots=True)
class Evaluator:
    rules: list[ActiveRule]
    windows: Windows = field(default_factory=Windows)

    @property
    def retention(self) -> timedelta:
        """Long enough for the widest window, plus slack for late events."""
        widest = max((a.params.get("window_minutes", 0) for a in self.rules), default=0)
        return timedelta(minutes=max(widest, 1) + 5)

    def feed(self, ev: Ev) -> list[Finding]:
        self.windows.add(ev)
        return [f for a in self.rules for f in a.rule.on_event(ev, self.windows, a.params)]

    def warm(self, events: Iterable[Ev]) -> None:
        """Fill the windows without raising anything."""
        for ev in events:
            self.feed(ev)

    def sweep(self, now: datetime) -> list[Finding]:
        self.windows.prune(now - self.retention, now - BASELINE - timedelta(hours=1))
        return [f for a in self.rules for f in a.rule.on_sweep(now, self.windows, a.params)]
