"""Users, their sessions, and the lockout shadow for unknown usernames."""

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAt, Timestamp, UpdatedAt, UuidPk


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role in ('admin','analyst')", name="role"),
        CheckConstraint("username = lower(username)", name="username_lower"),
    )

    id: Mapped[UuidPk]
    username: Mapped[str] = mapped_column(String(64), unique=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(120), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16))
    is_active: Mapped[bool] = mapped_column(default=True)
    failed_login_count: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[Timestamp | None]
    last_login_at: Mapped[Timestamp | None]
    mfa_secret_enc: Mapped[str | None] = mapped_column(String(512))
    mfa_enabled: Mapped[bool] = mapped_column(default=False)
    # Last accepted TOTP time step, so a code cannot be replayed.
    mfa_last_step: Mapped[int | None]
    created_at: Mapped[CreatedAt]


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    refresh_token_hash: Mapped[str] = mapped_column(String(64))
    previous_token_hash: Mapped[str | None] = mapped_column(String(64))
    rotated_at: Mapped[Timestamp | None]
    user_agent: Mapped[str] = mapped_column(String(400), default="")
    ip: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[CreatedAt]
    last_seen_at: Mapped[Timestamp]
    expires_at: Mapped[Timestamp]
    revoked_at: Mapped[Timestamp | None]

    user: Mapped[User] = relationship(lazy="raise")


class UnknownLogin(Base):
    """Failure counter for usernames that do not exist.

    Unknown names lock exactly like real ones, so lockout cannot be used to discover accounts.
    """

    __tablename__ = "unknown_logins"

    name_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    failed_login_count: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[Timestamp | None]
    updated_at: Mapped[UpdatedAt]
