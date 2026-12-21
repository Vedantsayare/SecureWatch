"""Plain data passed between the detector's parts. No database access here."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol

from app.db.models.enums import EventType, Severity, Stage
from app.detector.windows import Windows

FAILED = EventType.login_failed
SUCCESS = EventType.login_success


@dataclass(slots=True, frozen=True)
class Ev:
    """The part of an event that rules look at."""

    id: int
    at: datetime
    ip: str
    type: str
    description: str = ""
    username: str | None = None
    endpoint: str | None = None
    status: int | None = None
    user_agent: str | None = None
    payload: str = ""

    @property
    def path(self) -> str:
        return (self.endpoint or "").partition("?")[0]


@dataclass(slots=True)
class Finding:
    """A rule matched. The engine turns findings into alerts."""

    rule_key: str
    severity: Severity
    title: str
    description: str
    at: datetime
    source_ip: str | None = None
    username: str | None = None
    event: Ev | None = None
    # Evaluated only when a new alert is created; windows can be large.
    evidence: Callable[[], list[Ev]] = field(default=list)
    count: int = 1
    # How many fresh events are needed before a closed alert may be raised again.
    threshold: int = 1
    subject: str | None = None

    @property
    def dedup_key(self) -> str:
        parts = [self.rule_key, self.source_ip or self.subject or "-"]
        if self.username:
            parts.append(self.username)
        return ":".join(parts)[:255]


@dataclass(slots=True, frozen=True)
class Param:
    """Describes one tunable value, for validation and for the editing form."""

    label: str
    kind: Literal["count", "minutes", "days", "number", "paths"]
    default: Any
    minimum: float = 1
    maximum: float = 1000
    help: str = ""


class Rule(Protocol):
    @property
    def key(self) -> str: ...
    @property
    def title(self) -> str: ...
    @property
    def description(self) -> str: ...
    @property
    def severity(self) -> Severity: ...
    @property
    def mitre(self) -> str | None: ...
    @property
    def stage(self) -> Stage: ...
    @property
    def params(self) -> dict[str, Param]: ...

    def on_event(self, ev: Ev, windows: Windows, params: dict[str, Any]) -> list[Finding]: ...

    def on_sweep(
        self, now: datetime, windows: Windows, params: dict[str, Any]
    ) -> list[Finding]: ...


class BaseRule:
    """Defaults, so each rule only states what it does."""

    key: str
    title: str
    description: str
    severity: Severity
    mitre: str | None = None
    stage: Stage = Stage.recon
    params: dict[str, Param] = {}

    def on_event(self, ev: Ev, windows: Windows, params: dict[str, Any]) -> list[Finding]:
        return []

    def on_sweep(self, now: datetime, windows: Windows, params: dict[str, Any]) -> list[Finding]:
        return []
