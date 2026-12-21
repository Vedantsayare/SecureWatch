"""Shared schema building blocks."""

from datetime import datetime
from ipaddress import ip_address
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints


class Strict(BaseModel):
    """Request bodies: unknown fields are an error, which rules out mass assignment."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Out(BaseModel):
    """Response bodies, readable straight from ORM rows."""

    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("must include a timezone, for example 2025-01-31T09:30:00Z")
    return value


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("must not contain NUL characters")
    return value


def _ip(value: str) -> str:
    try:
        return str(ip_address(value.strip()))
    except ValueError as exc:
        raise ValueError("must be a valid IP address") from exc


AwareDatetime = Annotated[datetime, AfterValidator(_aware)]
IpStr = Annotated[str, StringConstraints(max_length=50), AfterValidator(_ip)]
Username = Annotated[
    str, StringConstraints(to_lower=True, min_length=3, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
]


type ShortText = Annotated[
    str, StringConstraints(min_length=1, max_length=120), AfterValidator(_no_nul)
]
type NoteText = Annotated[
    str, StringConstraints(min_length=1, max_length=4000), AfterValidator(_no_nul)
]
type ReasonText = Annotated[
    str, StringConstraints(min_length=3, max_length=500), AfterValidator(_no_nul)
]
type SearchText = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=200), AfterValidator(_no_nul)
]


class UserRef(Out):
    id: UUID
    username: str
    full_name: str
