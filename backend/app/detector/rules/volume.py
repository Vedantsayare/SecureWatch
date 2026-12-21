"""Statistical rule: unusually many events of one type."""

from datetime import datetime, timedelta
from statistics import fmean, pstdev
from typing import Any

from app.db.models.enums import Severity, Stage
from app.detector.types import BaseRule, Finding, Param
from app.detector.windows import Windows, hour_of


class VolumeAnomaly(BaseRule):
    key = "volume_anomaly"
    title = "Unusual event volume"
    description = "Far more events of one type this hour than in the past weeks."
    severity = Severity.medium
    stage = Stage.recon
    params = {
        "sigma": Param("Standard deviations", "number", 3, 1, 10),
        "baseline_days": Param("Baseline", "days", 28, 2, 28),
        "min_hours": Param(
            "Hours of history needed", "count", 48, 6, 672, help="Quiet until this much is known."
        ),
        "min_events": Param("Never below", "count", 150, 1, 100000, help="Events in the hour."),
    }

    def on_sweep(self, now: datetime, windows: Windows, params: dict[str, Any]) -> list[Finding]:
        current = hour_of(now)
        start = current - timedelta(days=params["baseline_days"])
        findings = []
        for event_type, hours in windows.hourly.items():
            count = hours.get(current, 0)
            past = {h: n for h, n in hours.items() if start <= h < current}
            if count < params["min_events"] or not past:
                continue
            # Quiet hours count as zero, from the first time this type was seen.
            span = int((current - min(past)).total_seconds() // 3600)
            if span < params["min_hours"]:
                continue
            series = [*past.values(), *([0] * (span - len(past)))]
            mean, deviation = fmean(series), pstdev(series)
            if count <= mean + params["sigma"] * deviation:
                continue
            label = event_type.replace("_", " ")
            findings.append(
                Finding(
                    rule_key=self.key,
                    severity=self.severity,
                    title=f"Unusual volume of {label} events",
                    description=f"{count} {label} events this hour. The usual figure is "
                    f"{mean:.1f} an hour, give or take {deviation:.1f}.",
                    at=now,
                    subject=event_type,
                    count=count,
                )
            )
        return findings
