"""Notifications, saved views, settings, audit trail and pipeline bookkeeping."""

import uuid
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, Index, String
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAt, Timestamp, UpdatedAt, UuidPk


class NotificationChannel(Base):
    __tablename__ = "notification_channels"
    __table_args__ = (CheckConstraint("kind in ('email','webhook')", name="kind"),)

    id: Mapped[UuidPk]
    kind: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(String(80))
    target: Mapped[str] = mapped_column(String(500))
    format: Mapped[str] = mapped_column(String(16), default="securewatch")
    secret_enc: Mapped[str | None] = mapped_column(String(512))
    enabled: Mapped[bool] = mapped_column(default=True)


class NotificationRule(Base):
    __tablename__ = "notification_rules"

    id: Mapped[UuidPk]
    channel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("notification_channels.id", ondelete="CASCADE")
    )
    min_severity: Mapped[str] = mapped_column(String(10))
    rule_keys: Mapped[list[str] | None] = mapped_column(ARRAY(String(48)))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class NotificationDelivery(Base):
    __tablename__ = "notification_deliveries"
    __table_args__ = (CheckConstraint("status in ('sent','failed')", name="status"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    # Empty for test messages and digests, which cover no single alert.
    alert_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("alerts.id", ondelete="CASCADE"), index=True
    )
    channel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("notification_channels.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(10))
    attempt: Mapped[int] = mapped_column(default=1)
    error: Mapped[str | None] = mapped_column(String(500))
    sent_at: Mapped[Timestamp]


class SavedView(Base):
    __tablename__ = "saved_views"

    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    page: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(80))
    query: Mapped[dict[str, Any]] = mapped_column(JSONB)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(48), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[UpdatedAt]


class AuditLog(Base):
    """Append only: the application role cannot update or delete, and a trigger refuses both."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_action_time", "action", "occurred_at"),
        Index("ix_audit_logs_occurred_at", "occurred_at"),
        Index("ix_audit_logs_target", "target_type", "target_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    occurred_at: Mapped[CreatedAt]
    # No foreign key: audit rows outlive whatever they describe.
    actor_id: Mapped[uuid.UUID | None]
    actor_username: Mapped[str | None] = mapped_column(String(128))
    action: Mapped[str] = mapped_column(String(48))
    target_type: Mapped[str | None] = mapped_column(String(32))
    target_id: Mapped[str | None] = mapped_column(String(64))
    source_ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(String(400))
    outcome: Mapped[str] = mapped_column(String(10), default="success")
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class StreamMessage(Base):
    """Short-lived log of pushed messages, so a reconnecting browser can catch up."""

    __tablename__ = "stream_messages"
    __table_args__ = (Index("ix_stream_messages_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[CreatedAt]


class DetectorState(Base):
    """Single row: how far the detector has read, and when it was last alive."""

    __tablename__ = "detector_state"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    last_event_id: Mapped[int] = mapped_column(BigInteger, default=0)
    heartbeat_at: Mapped[Timestamp | None]
