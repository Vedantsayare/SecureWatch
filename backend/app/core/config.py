"""Typed settings. The process refuses to start when configuration is unsafe."""

import sys
from functools import lru_cache
from typing import Literal, NoReturn

from pydantic import Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.passwords import password_problems

PLACEHOLDERS = {"", "change-me", "changeme", "change_me", "placeholder", "secret", "password"}
MIN_SECRET_LENGTH = 32


def is_placeholder(value: str) -> bool:
    return value.strip().lower() in PLACEHOLDERS


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=False)

    app_env: Literal["development", "test", "production"]
    app_base_url: str
    cors_allowed_origins: str
    require_admin_mfa: bool = False

    database_url: SecretStr
    app_db_user: str
    app_db_password: SecretStr

    jwt_secret: SecretStr
    csrf_secret: SecretStr
    totp_encryption_key: SecretStr

    seed_on_startup: bool = False
    seed_admin_username: str = ""
    seed_admin_email: str = ""
    seed_admin_password: SecretStr = SecretStr("")
    seed_analyst_username: str = ""
    seed_analyst_email: str = ""
    seed_analyst_password: SecretStr = SecretStr("")

    smtp_host: str = ""
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = "securewatch@example.com"
    allow_private_webhooks: bool = False

    blocklist_token: SecretStr
    self_monitoring: bool = True
    geoip_db_path: str = ""

    # Tuning. Defaults are right for production; tests and the load test override them.
    login_rate_limit: str = "10/minute"
    mfa_rate_limit: str = "10/minute"
    password_rate_limit: str = "5/minute"  # noqa: S105
    ingest_rate_limit: str = "1200/minute"
    sse_max_per_user: int = Field(default=5, ge=1)
    db_pool_size: int = Field(default=10, ge=1)

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_allowed_origins.split(",") if o.strip()]

    @model_validator(mode="after")
    def _refuse_unsafe_production(self) -> "Settings":
        if not self.is_production:
            return self
        problems: list[str] = []
        secrets = {
            "JWT_SECRET": self.jwt_secret,
            "CSRF_SECRET": self.csrf_secret,
            "TOTP_ENCRYPTION_KEY": self.totp_encryption_key,
            "BLOCKLIST_TOKEN": self.blocklist_token,
            "APP_DB_PASSWORD": self.app_db_password,
        }
        for name, secret in secrets.items():
            value = secret.get_secret_value()
            if is_placeholder(value):
                problems.append(f"{name} still has its placeholder value")
            elif len(value) < MIN_SECRET_LENGTH:
                problems.append(f"{name} must be at least {MIN_SECRET_LENGTH} characters")
        if len({s.get_secret_value() for s in secrets.values()}) != len(secrets):
            problems.append("secrets must all be different from each other")
        if "*" in self.cors_origins:
            problems.append("CORS_ALLOWED_ORIGINS must list explicit origins")
        if not self.app_base_url.startswith("https://"):
            problems.append("APP_BASE_URL must use https://")
        if self.seed_on_startup:
            for role, username, password in (
                ("ADMIN", self.seed_admin_username, self.seed_admin_password),
                ("ANALYST", self.seed_analyst_username, self.seed_analyst_password),
            ):
                problems += [
                    f"SEED_{role}_PASSWORD {p}"
                    for p in password_problems(password.get_secret_value(), username)
                ]
        if problems:
            raise ValueError("; ".join(problems))
        return self


def describe_errors(exc: ValidationError) -> list[str]:
    """Readable messages that never include the offending values."""
    lines = []
    for err in exc.errors(include_input=False, include_url=False, include_context=False):
        name = ".".join(str(p) for p in err["loc"]).upper()
        if err["type"] == "missing":
            lines.append(f"{name} is required but not set")
        else:
            msg = err["msg"].removeprefix("Value error, ")
            lines.append(f"{name}: {msg}" if name else msg)
    return lines


def _exit(exc: ValidationError) -> NoReturn:
    sys.stderr.write("SecureWatch cannot start: configuration is invalid.\n")
    for line in describe_errors(exc):
        for part in line.split("; "):
            sys.stderr.write(f"  - {part}\n")
    sys.stderr.write("See .env.example for the full list of variables.\n")
    raise SystemExit(78)


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as exc:
        _exit(exc)
