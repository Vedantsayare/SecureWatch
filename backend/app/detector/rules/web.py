"""Rules about web requests."""

import re
from datetime import datetime
from fnmatch import fnmatchcase
from typing import Any
from zoneinfo import ZoneInfo

from app.db.models.enums import EventType, Severity, Stage
from app.detector.rules.logins import minutes
from app.detector.types import BaseRule, Ev, Finding, Param
from app.detector.windows import Windows

DENIED = {EventType.unauthorized_access, EventType.forbidden_access}


def matches(path: str, patterns: list[str]) -> str | None:
    """The first glob that matches the path."""
    lowered = path.lower()
    return next((p for p in patterns if fnmatchcase(lowered, p.lower())), None)


class ProtectedEndpointProbing(BaseRule):
    key = "protected_endpoint_probing"
    title = "Protected endpoint probing"
    description = "Repeated refused requests (401 or 403) to protected paths."
    severity = Severity.medium
    mitre = "T1190"
    stage = Stage.recon
    params = {
        "threshold": Param("Refused requests", "count", 3, 2, 1000),
        "window_minutes": Param("Within", "minutes", 2, 1, 60),
        "high_threshold": Param("High from", "count", 10, 3, 10000),
        "paths": Param(
            "Protected paths",
            "paths",
            ["/admin*", "/api/internal*", "/config*"],
            help="One pattern per line. * matches anything.",
        ),
    }

    def on_event(self, ev: Ev, windows: Windows, params: dict[str, Any]) -> list[Finding]:
        refused = ev.type in DENIED or ev.status in (401, 403)
        pattern = matches(ev.path, params["paths"]) if refused else None
        if pattern is None:
            return []
        window = minutes(params["window_minutes"])
        series = windows.custom[self.key, ev.ip]
        series.add(ev)
        count = series.count(ev.at, window)
        if count < params["threshold"]:
            return []
        return [
            Finding(
                rule_key=self.key,
                severity=Severity.high if count >= params["high_threshold"] else self.severity,
                title=f"Probing of {pattern.rstrip('*')} from {ev.ip}",
                description=f"{ev.ip} was refused {count} times on protected paths such as "
                f"{ev.path[:120]} within {params['window_minutes']} minutes.",
                at=ev.at,
                source_ip=ev.ip,
                event=ev,
                evidence=lambda: series.within(ev.at, window),
                count=count,
                threshold=params["threshold"],
            )
        ]


SIGNATURES = {
    EventType.sql_injection_attempt: (
        "SQL injection",
        re.compile(
            r"('|%27)\s*(or|and)\s+['\d]|union\s+(all\s+)?select|;\s*drop\s+table|"
            r"information_schema|sleep\(\d|benchmark\(|waitfor\s+delay|or\s+1\s*=\s*1",
            re.I,
        ),
    ),
    EventType.xss_attempt: (
        "cross-site scripting",
        re.compile(r"<\s*script|javascript:|\bon(error|load|mouseover|focus)\s*=|%3cscript", re.I),
    ),
    EventType.path_traversal_attempt: (
        "path traversal",
        re.compile(r"(\.\./){2,}|(\.\.\\){2,}|(%2e%2e(%2f|/)){2,}|/etc/passwd|win\.ini", re.I),
    ),
}


def injection_kind(ev: Ev) -> str | None:
    if ev.type in SIGNATURES:
        return SIGNATURES[EventType(ev.type)][0]
    text = f"{ev.endpoint or ''}\n{ev.description}\n{ev.user_agent or ''}\n{ev.payload}"
    return next((label for label, pattern in SIGNATURES.values() if pattern.search(text)), None)


class InjectionSignatures(BaseRule):
    key = "injection_signatures"
    title = "Injection attempt"
    description = "SQL injection, cross-site scripting or path traversal in a request."
    severity = Severity.high
    mitre = "T1190"
    stage = Stage.access

    def on_event(self, ev: Ev, windows: Windows, params: dict[str, Any]) -> list[Finding]:
        kind = injection_kind(ev)
        if kind is None:
            return []
        where = f" on {ev.path[:120]}" if ev.path else ""
        return [
            Finding(
                rule_key=self.key,
                severity=self.severity,
                title=f"Injection attempts from {ev.ip}",
                description=f"{ev.ip} sent a request that looks like {kind}{where}.",
                at=ev.at,
                source_ip=ev.ip,
                event=ev,
                evidence=lambda: [ev],
            )
        ]


class EndpointEnumeration(BaseRule):
    key = "endpoint_enumeration"
    title = "Endpoint enumeration"
    description = "One address requests many different paths that do not exist."
    severity = Severity.medium
    mitre = "T1595"
    stage = Stage.recon
    params = {
        "distinct_paths": Param("Different missing paths", "count", 15, 3, 1000),
        "window_minutes": Param("Within", "minutes", 2, 1, 60),
    }

    def on_event(self, ev: Ev, windows: Windows, params: dict[str, Any]) -> list[Finding]:
        if ev.type != EventType.not_found_enum or not ev.path:
            return []
        window = minutes(params["window_minutes"])
        paths = windows.paths_of_ip[ev.type, ev.ip].count(ev.at, window)
        if paths < params["distinct_paths"]:
            return []
        series = windows.by_ip[ev.type, ev.ip]
        return [
            Finding(
                rule_key=self.key,
                severity=self.severity,
                title=f"Endpoint enumeration from {ev.ip}",
                description=f"{ev.ip} requested {paths} different missing paths within "
                f"{params['window_minutes']} minutes.",
                at=ev.at,
                source_ip=ev.ip,
                event=ev,
                evidence=lambda: series.within(ev.at, window),
                count=paths,
                threshold=params["distinct_paths"],
            )
        ]


def within_hours(at: datetime, hours: dict[str, Any]) -> bool:
    local = at.astimezone(ZoneInfo(hours["timezone"]))
    clock = f"{local:%H:%M}"
    return local.isoweekday() in hours["days"] and hours["start"] <= clock < hours["end"]


class OffHoursAdmin(BaseRule):
    key = "off_hours_admin"
    title = "Admin access outside business hours"
    description = "The admin area was used outside the business hours set in Settings."
    severity = Severity.low
    mitre = "T1078"
    stage = Stage.access
    params = {"paths": Param("Admin paths", "paths", ["/admin*"], help="One pattern per line.")}

    def on_event(self, ev: Ev, windows: Windows, params: dict[str, Any]) -> list[Finding]:
        refused = ev.type in DENIED or (ev.status is not None and ev.status >= 400)
        if refused or ev.type == EventType.login_failed or not matches(ev.path, params["paths"]):
            return []
        hours = params["business_hours"]
        if within_hours(ev.at, hours):
            return []
        local = ev.at.astimezone(ZoneInfo(hours["timezone"]))
        who = ev.username or ev.ip
        return [
            Finding(
                rule_key=self.key,
                severity=self.severity,
                title=f"{who} used the admin area outside business hours",
                description=f"{who} opened {ev.path[:120]} at {local:%H:%M} on {local:%A} "
                f"({hours['timezone']}).",
                at=ev.at,
                source_ip=ev.ip,
                username=ev.username,
                event=ev,
                evidence=lambda: [ev],
            )
        ]


class WatchlistHit(BaseRule):
    key = "watchlist_hit"
    title = "Watched address seen"
    description = "Any activity from an address on the watchlist."
    severity = Severity.medium
    stage = Stage.recon

    def on_event(self, ev: Ev, windows: Windows, params: dict[str, Any]) -> list[Finding]:
        if ev.ip not in windows.watchlist:
            return []
        reason = windows.watchlist[ev.ip]
        return [
            Finding(
                rule_key=self.key,
                severity=self.severity,
                title=f"Watched address {ev.ip} is active",
                description=f"{ev.ip} is on the watchlist"
                + (f" ({reason})." if reason else ".")
                + f" Latest activity: {ev.type.replace('_', ' ')}.",
                at=ev.at,
                source_ip=ev.ip,
                event=ev,
                evidence=lambda: [ev],
            )
        ]
