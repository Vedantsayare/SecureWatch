"""In-memory sliding windows. Rebuilt from the database when the detector starts.

All windows are measured in event time and cover (now - length, now], so a replay of
stored events gives the same answers as the live run did.
"""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.detector.types import Ev

EVIDENCE_LIMIT = 500


class Series:
    """Events in time order. Late arrivals are inserted where they belong."""

    __slots__ = ("events", "times")

    def __init__(self) -> None:
        self.times: list[datetime] = []
        self.events: list[Ev] = []

    def add(self, ev: Ev) -> None:
        if not self.times or ev.at >= self.times[-1]:
            self.times.append(ev.at)
            self.events.append(ev)
        else:
            i = bisect_right(self.times, ev.at)
            self.times.insert(i, ev.at)
            self.events.insert(i, ev)

    def _bounds(self, now: datetime, length: timedelta) -> tuple[int, int]:
        return bisect_right(self.times, now - length), bisect_right(self.times, now)

    def count(self, now: datetime, length: timedelta) -> int:
        lo, hi = self._bounds(now, length)
        return hi - lo

    def within(self, now: datetime, length: timedelta) -> list[Ev]:
        lo, hi = self._bounds(now, length)
        return self.events[max(lo, hi - EVIDENCE_LIMIT) : hi]

    def prune(self, before: datetime) -> bool:
        i = bisect_right(self.times, before)
        if i:
            del self.times[:i]
            del self.events[:i]
        return not self.times


class Latest:
    """For each distinct value, when it was last seen."""

    __slots__ = ("seen",)

    def __init__(self) -> None:
        self.seen: dict[str, datetime] = {}

    def add(self, value: str, at: datetime) -> None:
        current = self.seen.get(value)
        if current is None or at > current:
            self.seen[value] = at

    def count(self, now: datetime, length: timedelta) -> int:
        cutoff = now - length
        return sum(1 for at in self.seen.values() if at > cutoff)

    def prune(self, before: datetime) -> bool:
        self.seen = {v: at for v, at in self.seen.items() if at > before}
        return not self.seen


def hour_of(at: datetime) -> datetime:
    return at.replace(minute=0, second=0, microsecond=0)


class Windows:
    """Everything the rules remember about recent events."""

    def __init__(self) -> None:
        self.by_ip: defaultdict[tuple[str, str], Series] = defaultdict(Series)
        self.by_user: defaultdict[tuple[str, str], Series] = defaultdict(Series)
        # Derived series, filled by the rule that owns the name.
        self.custom: defaultdict[tuple[str, str], Series] = defaultdict(Series)
        self.users_of_ip: defaultdict[tuple[str, str], Latest] = defaultdict(Latest)
        self.ips_of_user: defaultdict[tuple[str, str], Latest] = defaultdict(Latest)
        self.paths_of_ip: defaultdict[tuple[str, str], Latest] = defaultdict(Latest)
        # When each account was first seen signing in from each address.
        self.known_ips: defaultdict[str, dict[str, datetime]] = defaultdict(dict)
        # Events per type and hour, the baseline for volume anomalies.
        self.hourly: defaultdict[str, dict[datetime, int]] = defaultdict(dict)
        self.watchlist: dict[str, str | None] = {}

    def add(self, ev: Ev) -> None:
        self.by_ip[ev.type, ev.ip].add(ev)
        if ev.username:
            self.by_user[ev.type, ev.username].add(ev)
            self.users_of_ip[ev.type, ev.ip].add(ev.username, ev.at)
            self.ips_of_user[ev.type, ev.username].add(ev.ip, ev.at)
            if ev.type == "login_success":
                self.learn_login(ev.username, ev.ip, ev.at)
        if ev.path:
            self.paths_of_ip[ev.type, ev.ip].add(ev.path, ev.at)
        self.count_hour(ev.type, hour_of(ev.at), 1)

    def learn_login(self, username: str, ip: str, at: datetime) -> None:
        known = self.known_ips[username]
        if ip not in known or at < known[ip]:
            known[ip] = at

    def count_hour(self, event_type: str, hour: datetime, n: int) -> None:
        hours = self.hourly[event_type]
        hours[hour] = hours.get(hour, 0) + n

    def prune(self, before: datetime, baseline_before: datetime) -> None:
        for series in (self.by_ip, self.by_user, self.custom):
            for key in [k for k, s in series.items() if s.prune(before)]:
                del series[key]
        for table in (self.users_of_ip, self.ips_of_user, self.paths_of_ip):
            for key in [k for k, v in table.items() if v.prune(before)]:
                del table[key]
        for hours in self.hourly.values():
            for hour in [h for h in hours if h < baseline_before]:
                del hours[hour]
