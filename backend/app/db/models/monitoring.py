"""Sensors, events, rules, alerts, incidents and per-address intelligence."""

import uuid
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAt, Timestamp, UpdatedAt, UuidPk
from app.db.models.identity import User

SEVERITY_CHECK = "severity in ('low','medium','high','critical')"


class Sensor(Base):
    __tablename__ = "sensors"
    __table_args__ = (
        CheckConstraint("kind in ('app','logtail','simulator','manual')", name="kind"),
    )

    id: Mapped[UuidPk]
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(16))
    api_key_hash: Mapped[str] = mapped_column(String(64))
    key_prefix: Mapped[str] = mapped_column(String(16), unique=True)
    last_seen_at: Mapped[Timestamp | None]
    is_active: Mapped[bool] = mapped_column(default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[CreatedAt]


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(SEVERITY_CHECK, name="severity"),
        CheckConstraint("triage_status in ('new','reviewed','dismissed')", name="triage_status"),
        Index("ix_events_occurred_at_id", text("occurred_at DESC"), text("id DESC")),
        Index("ix_events_occurred_at_brin", "occurred_at", postgresql_using="brin"),
        Index("ix_events_ip_type_time", "source_ip", "event_type", "occurred_at"),
        Index("ix_events_type_time", "event_type", "occurred_at"),
        Index("ix_events_severity_time", "severity", "occurred_at"),
        Index("ix_events_username_time", "username", "occurred_at"),
        Index("ix_events_received_at", "received_at"),
        Index(
            "ix_events_description_trgm",
            "description",
            postgresql_using="gin",
            postgresql_ops={"description": "gin_trgm_ops"},
        ),
        Index(
            "ix_events_endpoint_trgm",
            "endpoint",
            postgresql_using="gin",
            postgresql_ops={"endpoint": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    occurred_at: Mapped[Timestamp]
    received_at: Mapped[Timestamp] = mapped_column(server_default=text("now()"))
    source_ip: Mapped[str] = mapped_column(INET)
    event_type: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(String(1000))
    severity: Mapped[str] = mapped_column(String(10))
    username: Mapped[str | None] = mapped_column(String(128))
    endpoint: Mapped[str | None] = mapped_column(String(1000))
    http_method: Mapped[str | None] = mapped_column(String(10))
    status_code: Mapped[int | None] = mapped_column(SmallInteger)
    user_agent: Mapped[str | None] = mapped_column(String(400))
    country_code: Mapped[str | None] = mapped_column(String(2))
    sensor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sensors.id"))
    triage_status: Mapped[str] = mapped_column(String(10), default="new", server_default="new")
    analyst_notes: Mapped[str | None] = mapped_column(Text)
    raw: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class DetectionRule(Base):
    __tablename__ = "detection_rules"

    id: Mapped[UuidPk]
    key: Mapped[str] = mapped_column(String(48), unique=True)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(default=True)
    severity_default: Mapped[str] = mapped_column(String(10))
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    mitre_technique: Mapped[str | None] = mapped_column(String(16))
    kill_chain_stage: Mapped[str] = mapped_column(String(12))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[UpdatedAt]


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint(SEVERITY_CHECK, name="severity"),
        CheckConstraint("status in ('open','investigating','resolved')", name="status"),
        CheckConstraint("stage in ('recon','access','compromise','impact')", name="stage"),
        Index("ix_incidents_status_last_seen", "status", "last_seen"),
        Index("ix_incidents_primary_ip", "primary_ip"),
    )

    id: Mapped[UuidPk]
    title: Mapped[str] = mapped_column(String(200))
    severity: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(16), default="open")
    primary_ip: Mapped[str | None] = mapped_column(INET)
    first_seen: Mapped[Timestamp]
    last_seen: Mapped[Timestamp]
    stage: Mapped[str] = mapped_column(String(12))
    summary: Mapped[str] = mapped_column(Text, default="")
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    assignee: Mapped[User | None] = relationship(lazy="raise")


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint(SEVERITY_CHECK, name="severity"),
        CheckConstraint(
            "status in ('open','investigating','resolved','false_positive')", name="status"
        ),
        Index(
            "uq_alerts_active_dedup_key",
            "dedup_key",
            unique=True,
            postgresql_where=text("status in ('open','investigating')"),
        ),
        Index("ix_alerts_dedup_last_seen", "dedup_key", "last_seen"),
        Index("ix_alerts_status_last_seen", "status", "last_seen"),
        Index("ix_alerts_source_ip", "source_ip"),
        Index("ix_alerts_username", "username"),
        Index("ix_alerts_incident_id", "incident_id"),
        Index("ix_alerts_created_at", "created_at"),
    )

    id: Mapped[UuidPk]
    rule_key: Mapped[str] = mapped_column(String(48), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(16), default="open")
    source_ip: Mapped[str | None] = mapped_column(INET)
    username: Mapped[str | None] = mapped_column(String(128))
    first_seen: Mapped[Timestamp]
    last_seen: Mapped[Timestamp]
    event_count: Mapped[int] = mapped_column(default=1)
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    mitre_technique: Mapped[str | None] = mapped_column(String(16))
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incidents.id", ondelete="SET NULL")
    )
    dedup_key: Mapped[str] = mapped_column(String(255))
    risk_points: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
    resolved_at: Mapped[Timestamp | None]
    resolution_reason: Mapped[str | None] = mapped_column(Text)

    assignee: Mapped[User | None] = relationship(lazy="raise")


class AlertEvent(Base):
    __tablename__ = "alert_events"
    __table_args__ = (Index("ix_alert_events_event_id", "event_id"),)

    alert_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("alerts.id", ondelete="CASCADE"), primary_key=True
    )
    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), primary_key=True
    )


class AlertNote(Base):
    __tablename__ = "alert_notes"

    id: Mapped[UuidPk]
    alert_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("alerts.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[CreatedAt]

    author: Mapped[User | None] = relationship(lazy="raise")


class IpIntel(Base):
    __tablename__ = "ip_intel"
    __table_args__ = (
        CheckConstraint("risk_score between 0 and 100", name="risk_score"),
        Index("ix_ip_intel_risk_score", "risk_score"),
    )

    ip: Mapped[str] = mapped_column(INET, primary_key=True)
    risk_score: Mapped[int] = mapped_column(default=0)
    first_seen: Mapped[Timestamp | None]
    last_seen: Mapped[Timestamp | None]
    event_count: Mapped[int] = mapped_column(BigInteger, default=0)
    alert_count: Mapped[int] = mapped_column(default=0)
    country_code: Mapped[str | None] = mapped_column(String(2))
    asn: Mapped[int | None] = mapped_column(BigInteger)
    watchlisted: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    # A watched address is only observed. A blocked one is also published in blocklist.txt.
    blocked: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    watch_reason: Mapped[str | None] = mapped_column(String(500))
    watch_expires_at: Mapped[Timestamp | None]
    notes: Mapped[str | None] = mapped_column(Text)
