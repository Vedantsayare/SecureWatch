"""Rules about sign-in behaviour."""

from datetime import timedelta
from typing import Any

from app.db.models.enums import EventType, Severity, Stage
from app.detector.types import FAILED, SUCCESS, BaseRule, Ev, Finding, Param
from app.detector.windows import Windows


def minutes(value: Any) -> timedelta:
    return timedelta(minutes=float(value))


class BruteForce(BaseRule):
    key = "brute_force"
    title = "Brute force"
    description = "Repeated failed logins from one address in a short time."
    severity = Severity.high
    mitre = "T1110.001"
    stage = Stage.access
    params = {
        "threshold": Param("Failed logins", "count", 5, 2, 1000),
        "window_minutes": Param("Within", "minutes", 5, 1, 60),
        "critical_threshold": Param("Critical from", "count", 20, 3, 10000),
    }

    def on_event(self, ev: Ev, windows: Windows, params: dict[str, Any]) -> list[Finding]:
        if ev.type != FAILED:
            return []
        window = minutes(params["window_minutes"])
        series = windows.by_ip[ev.type, ev.ip]
        count = series.count(ev.at, window)
        if count < params["threshold"]:
            return []
        critical = count >= params["critical_threshold"]
        return [
            Finding(
                rule_key=self.key,
                severity=Severity.critical if critical else self.severity,
                title=f"Brute force from {ev.ip}",
                description=f"{count} failed logins from {ev.ip} within "
                f"{params['window_minutes']} minutes.",
                at=ev.at,
                source_ip=ev.ip,
                event=ev,
                evidence=lambda: series.within(ev.at, window),
                count=count,
                threshold=params["threshold"],
            )
        ]


class CredentialStuffing(BaseRule):
    key = "credential_stuffing"
    title = "Credential stuffing"
    description = "One address fails to log in to many different accounts."
    severity = Severity.high
    mitre = "T1110.004"
    stage = Stage.access
    params = {
        "usernames": Param("Different usernames", "count", 5, 2, 1000),
        "window_minutes": Param("Within", "minutes", 10, 1, 60),
    }

    def on_event(self, ev: Ev, windows: Windows, params: dict[str, Any]) -> list[Finding]:
        if ev.type != FAILED or not ev.username:
            return []
        window = minutes(params["window_minutes"])
        users = windows.users_of_ip[ev.type, ev.ip].count(ev.at, window)
        if users < params["usernames"]:
            return []
        series = windows.by_ip[ev.type, ev.ip]
        return [
            Finding(
                rule_key=self.key,
                severity=self.severity,
                title=f"Credential stuffing from {ev.ip}",
                description=f"{ev.ip} failed to log in to {users} different accounts within "
                f"{params['window_minutes']} minutes.",
                at=ev.at,
                source_ip=ev.ip,
                event=ev,
                evidence=lambda: series.within(ev.at, window),
                count=users,
                threshold=params["usernames"],
            )
        ]


class DistributedBruteForce(BaseRule):
    key = "distributed_brute_force"
    title = "Distributed brute force"
    description = "Many addresses fail to log in to the same account."
    severity = Severity.high
    mitre = "T1110.003"
    stage = Stage.access
    params = {
        "addresses": Param("Different addresses", "count", 10, 2, 1000),
        "window_minutes": Param("Within", "minutes", 10, 1, 60),
    }

    def on_event(self, ev: Ev, windows: Windows, params: dict[str, Any]) -> list[Finding]:
        if ev.type != FAILED or not ev.username:
            return []
        window = minutes(params["window_minutes"])
        addresses = windows.ips_of_user[ev.type, ev.username].count(ev.at, window)
        if addresses < params["addresses"]:
            return []
        series = windows.by_user[ev.type, ev.username]
        return [
            Finding(
                rule_key=self.key,
                severity=self.severity,
                title=f"Distributed brute force on {ev.username}",
                description=f"{addresses} addresses failed to log in as {ev.username} within "
                f"{params['window_minutes']} minutes.",
                at=ev.at,
                username=ev.username,
                event=ev,
                evidence=lambda: series.within(ev.at, window),
                count=addresses,
                threshold=params["addresses"],
            )
        ]


class SuccessAfterFailures(BaseRule):
    key = "success_after_failures"
    title = "Login after repeated failures"
    description = "A successful login right after many failures from the same address or account."
    severity = Severity.critical
    mitre = "T1078"
    stage = Stage.compromise
    params = {
        "failures": Param("Failures before the login", "count", 5, 2, 1000),
        "window_minutes": Param("Within", "minutes", 10, 1, 60),
    }

    def on_event(self, ev: Ev, windows: Windows, params: dict[str, Any]) -> list[Finding]:
        if ev.type != SUCCESS:
            return []
        window = minutes(params["window_minutes"])
        candidates = [windows.by_ip[FAILED, ev.ip]]
        if ev.username:
            candidates.append(windows.by_user[FAILED, ev.username])
        series = max(candidates, key=lambda s: s.count(ev.at, window))
        failures = series.count(ev.at, window)
        if failures < params["failures"]:
            return []
        who = ev.username or "an account"
        return [
            Finding(
                rule_key=self.key,
                severity=self.severity,
                title=f"{who} logged in after {failures} failures",
                description=f"{ev.ip} logged in as {who} after {failures} failed attempts within "
                f"{params['window_minutes']} minutes. The account may be compromised.",
                at=ev.at,
                source_ip=ev.ip,
                username=ev.username,
                event=ev,
                evidence=lambda: [*series.within(ev.at, window), ev],
                count=failures + 1,
            )
        ]


class PrivilegeEscalationChain(BaseRule):
    key = "privilege_escalation_chain"
    title = "Privilege change after a new login location"
    description = "An account gains privileges shortly after signing in from an unknown address."
    severity = Severity.critical
    mitre = "T1068"
    stage = Stage.compromise
    params = {"window_minutes": Param("Within", "minutes", 15, 1, 120)}

    def on_event(self, ev: Ev, windows: Windows, params: dict[str, Any]) -> list[Finding]:
        if ev.type != EventType.privilege_change or not ev.username:
            return []
        window = minutes(params["window_minutes"])
        known = windows.known_ips.get(ev.username, {})
        logins = [
            login
            for login in windows.by_user[SUCCESS, ev.username].within(ev.at, window)
            if known.get(login.ip, ev.at) > ev.at - window
        ]
        if not logins:
            return []
        origin = logins[-1].ip
        return [
            Finding(
                rule_key=self.key,
                severity=self.severity,
                title=f"{ev.username} gained privileges after a login from a new address",
                description=f"{ev.username} logged in from {origin}, an address never seen for "
                f"this account, and changed privileges within "
                f"{params['window_minutes']} minutes.",
                at=ev.at,
                source_ip=origin,
                username=ev.username,
                event=ev,
                evidence=lambda: [*logins, ev],
                count=len(logins) + 1,
            )
        ]
