"""Address parsing with user-facing errors."""

import ipaddress

from app.core.errors import AppError


def parse_ip(value: str) -> str:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError as exc:
        raise AppError(422, "bad_ip", "That is not a valid IP address.") from exc


def parse_ip_or_network(value: str) -> str:
    if "/" not in value:
        return parse_ip(value)
    try:
        return str(ipaddress.ip_network(value.strip(), strict=False))
    except ValueError as exc:
        raise AppError(422, "bad_ip", "That is not a valid address range.") from exc
