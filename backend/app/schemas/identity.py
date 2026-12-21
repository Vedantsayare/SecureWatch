"""Authentication, sessions and user management schemas."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import EmailStr, Field, StringConstraints

from app.db.models.enums import Role
from app.schemas.common import Out, ShortText, Strict, Username

Password = Annotated[str, StringConstraints(strip_whitespace=False, min_length=1, max_length=128)]
TotpCode = Annotated[str, StringConstraints(pattern=r"^\d{6}$")]


class LoginIn(Strict):
    username: Annotated[str, StringConstraints(to_lower=True, min_length=1, max_length=128)]
    password: Password


class MfaLoginIn(Strict):
    mfa_token: Annotated[str, StringConstraints(max_length=1000)]
    code: TotpCode


class CodeIn(Strict):
    code: TotpCode


class MfaDisableIn(Strict):
    password: Password
    code: TotpCode


class PasswordChangeIn(Strict):
    current_password: Password
    new_password: Password


class MeOut(Out):
    id: UUID
    username: str
    email: str
    full_name: str
    role: Role
    mfa_enabled: bool
    mfa_setup_required: bool = False
    last_login_at: datetime | None


class LoginOut(Out):
    status: Literal["ok", "mfa_required"]
    user: MeOut | None = None
    mfa_token: str | None = None


class MfaSetupOut(Out):
    secret: str
    otpauth_uri: str


class SessionOut(Out):
    id: UUID
    user_agent: str
    ip: str | None
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    current: bool = False


class UserOut(Out):
    id: UUID
    username: str
    email: str
    full_name: str
    role: Role
    is_active: bool
    mfa_enabled: bool
    locked_until: datetime | None
    failed_login_count: int
    last_login_at: datetime | None
    created_at: datetime


class UserCreate(Strict):
    username: Username
    email: EmailStr
    full_name: ShortText
    role: Role
    password: Password


class UserUpdate(Strict):
    email: EmailStr | None = None
    full_name: ShortText | None = None
    role: Role | None = None
    is_active: bool | None = None
    password: Password | None = Field(default=None, description="Set a new password")
    reset_mfa: bool = False
