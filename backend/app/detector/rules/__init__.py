"""The rule catalogue."""

from typing import Any

from app.core.errors import AppError
from app.detector.rules.logins import (
    BruteForce,
    CredentialStuffing,
    DistributedBruteForce,
    PrivilegeEscalationChain,
    SuccessAfterFailures,
)
from app.detector.rules.volume import VolumeAnomaly
from app.detector.rules.web import (
    EndpointEnumeration,
    InjectionSignatures,
    OffHoursAdmin,
    ProtectedEndpointProbing,
    WatchlistHit,
)
from app.detector.types import Param, Rule

CATALOGUE: tuple[Rule, ...] = (
    BruteForce(),
    ProtectedEndpointProbing(),
    CredentialStuffing(),
    DistributedBruteForce(),
    SuccessAfterFailures(),
    InjectionSignatures(),
    EndpointEnumeration(),
    PrivilegeEscalationChain(),
    OffHoursAdmin(),
    VolumeAnomaly(),
    WatchlistHit(),
)
RULES: dict[str, Rule] = {rule.key: rule for rule in CATALOGUE}

# A second threshold only makes sense above the first.
ORDERED = {
    "brute_force": ("threshold", "critical_threshold"),
    "protected_endpoint_probing": ("threshold", "high_threshold"),
}


def default_params(rule: Rule) -> dict[str, Any]:
    return {name: spec.default for name, spec in rule.params.items()}


def _check(spec: Param, value: Any) -> Any:
    def bad(message: str) -> AppError:
        return AppError(422, "bad_params", f"{spec.label}: {message}")

    if spec.kind == "paths":
        if not isinstance(value, list) or not 1 <= len(value) <= 30:
            raise bad("enter between 1 and 30 patterns.")
        for item in value:
            if not isinstance(item, str) or not item.startswith("/") or len(item) > 200:
                raise bad("each pattern must start with / and be at most 200 characters.")
        return value
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise bad("must be a number.")
    if not spec.minimum <= value <= spec.maximum:
        raise bad(f"must be between {spec.minimum:g} and {spec.maximum:g}.")
    if spec.kind == "number":
        return value
    if value != int(value):
        raise bad("must be a whole number.")
    return int(value)


def validate_params(rule: Rule, params: dict[str, Any]) -> dict[str, Any]:
    """Complete and check a set of parameters. Unknown names are an error."""
    unknown = params.keys() - rule.params.keys()
    if unknown:
        raise AppError(422, "bad_params", f"Unknown setting: {', '.join(sorted(unknown))}.")
    merged = {**default_params(rule), **params}
    checked = {name: _check(spec, merged[name]) for name, spec in rule.params.items()}
    if rule.key in ORDERED:
        low, high = ORDERED[rule.key]
        if checked[high] <= checked[low]:
            upper, lower = rule.params[high].label, rule.params[low].label.lower()
            raise AppError(422, "bad_params", f"{upper} must be higher than {lower}.")
    return checked
