"""Send alerts to e-mail and webhook channels, with routing, retries and digests."""

import asyncio
import hashlib
import hmac
import ipaddress
import json
import logging
import socket
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from email.message import EmailMessage
from html import escape
from typing import Any
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

import aiosmtplib
import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.config import get_settings
from app.core.logging import redact_text
from app.db.base import utcnow
from app.db.models import Alert, NotificationChannel, NotificationDelivery, NotificationRule
from app.db.models.enums import ChannelKind, DeliveryStatus, Severity, WebhookFormat
from app.db.session import session_factory
from app.detector.engine import Raised

log = logging.getLogger("securewatch.notifier")

ATTEMPTS = 3
BACKOFF = (1.0, 4.0)
TIMEOUT = 10
PER_MINUTE = 10
DIGEST_AFTER = 60.0


class DeliveryError(Exception):
    """A message that is safe to show in the delivery log."""


# --- Message content ----------------------------------------------------------


def alert_facts(alert: Alert) -> dict[str, Any]:
    base = get_settings().app_base_url.rstrip("/")
    return {
        "id": str(alert.id),
        "title": alert.title,
        "description": alert.description,
        "severity": alert.severity,
        "status": alert.status,
        "rule": alert.rule_key,
        "source_ip": alert.source_ip,
        "username": alert.username,
        "first_seen": alert.first_seen.isoformat(),
        "last_seen": alert.last_seen.isoformat(),
        "event_count": alert.event_count,
        "url": f"{base}/alerts/{alert.id}",
    }


def _one_line(value: str) -> str:
    """Header values must not contain line breaks, whatever an attacker sent us."""
    return " ".join(value.split())


def email_message(to: str, subject: str, facts: list[dict[str, Any]]) -> EmailMessage:
    message = EmailMessage()
    message["From"] = get_settings().smtp_from
    message["To"] = to
    message["Subject"] = _one_line(subject)[:200]
    text_parts, html_parts = [], []
    for f in facts:
        rows = [
            ("Severity", str(f["severity"]).capitalize()),
            ("Source", f["source_ip"] or "Not tied to one address"),
            ("Last seen", f["last_seen"]),
            ("Events", str(f["event_count"])),
        ]
        listing = "\n".join(f"{k + ':':<11}{v}" for k, v in rows)
        text_parts.append(f"{f['title']}\n\n{f['description']}\n\n{listing}\n\n{f['url']}\n")
        cells = "".join(
            f'<tr><td style="padding:2px 16px 2px 0;color:#565C60">{escape(k)}</td>'
            f"<td>{escape(v)}</td></tr>"
            for k, v in rows
        )
        html_parts.append(
            f'<h2 style="font-size:17px;margin:0 0 8px">{escape(f["title"])}</h2>'
            f'<p style="margin:0 0 12px">{escape(f["description"])}</p>'
            f'<table style="border-collapse:collapse;margin:0 0 12px">{cells}</table>'
            f'<p style="margin:0 0 24px"><a href="{escape(f["url"])}" style="color:#1F4E5F">'
            "Open the alert</a></p>"
        )
    message.set_content("\n---\n\n".join(text_parts))
    message.add_alternative(
        '<!doctype html><html lang="en"><body style="font:14px/1.5 sans-serif;color:#1E2326">'
        + "".join(html_parts)
        + "</body></html>",
        subtype="html",
    )
    return message


def webhook_body(fmt: str, title: str, facts: list[dict[str, Any]]) -> dict[str, Any]:
    lines = [
        f"[{str(f['severity']).upper()}] {f['title']} - {f['description']} {f['url']}"
        for f in facts
    ]
    plain = "\n".join([title, *lines])
    if fmt == WebhookFormat.slack:
        # Slack treats these three characters as markup; attacker text must stay text.
        safe = plain.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return {"text": safe}
    if fmt == WebhookFormat.discord:
        return {"content": plain[:1900], "allowed_mentions": {"parse": []}}
    if fmt == WebhookFormat.teams:
        card = {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": [{"type": "TextBlock", "text": line, "wrap": True} for line in [title, *lines]],
        }
        kind = "application/vnd.microsoft.card.adaptive"
        return {"type": "message", "attachments": [{"contentType": kind, "content": card}]}
    return {"event": "alert", "title": title, "sent_at": utcnow().isoformat(), "alerts": facts}


# --- Transport ------------------------------------------------------------------


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


async def resolve_target(url: str) -> tuple[str, str]:
    """Resolve once, refuse private addresses, and return (address, host).

    The request then goes to that exact address, so DNS cannot change its answer between
    the check and the connection.
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise DeliveryError("The webhook address must start with http:// or https://.")
    allow_private = get_settings().allow_private_webhooks
    if parts.scheme == "http" and not allow_private:
        raise DeliveryError("The webhook address must use https://.")
    if parts.username or parts.password:
        raise DeliveryError("The webhook address must not contain a user name.")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
        loop = asyncio.get_running_loop()
        found = await loop.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
    except (OSError, ValueError) as exc:
        raise DeliveryError("The webhook host name could not be resolved.") from exc
    addresses = [str(info[4][0]) for info in found]
    if not allow_private:
        for address in addresses:
            ip = ipaddress.ip_address(address.partition("%")[0])
            ip = getattr(ip, "ipv4_mapped", None) or ip
            if not ip.is_global or ip.is_multicast:
                raise DeliveryError("The webhook address points to a private network.")
    return addresses[0], parts.hostname


async def send_webhook(channel: NotificationChannel, body: dict[str, Any]) -> None:
    address, host = await resolve_target(channel.target)
    parts = urlsplit(channel.target)
    literal = f"[{address}]" if ":" in address else address
    netloc = f"{literal}:{parts.port}" if parts.port else literal
    payload = json.dumps(body).encode()
    headers = {
        "Content-Type": "application/json",
        "Host": f"{host}:{parts.port}" if parts.port else host,
        "User-Agent": "SecureWatch/1.0",
    }
    if channel.secret_enc:
        headers["X-SecureWatch-Signature"] = sign(security.decrypt(channel.secret_enc), payload)
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=False) as client:
            response = await client.post(
                urlunsplit((parts.scheme, netloc, parts.path or "/", parts.query, "")),
                content=payload,
                headers=headers,
                extensions={"sni_hostname": host},
            )
    except httpx.HTTPError as exc:
        raise DeliveryError(f"Could not reach the webhook ({type(exc).__name__}).") from exc
    if response.status_code >= 300:
        raise DeliveryError(f"The webhook answered with status {response.status_code}.")


async def send_email(message: EmailMessage) -> None:
    settings = get_settings()
    if not settings.smtp_host:
        raise DeliveryError("No mail server is configured (SMTP_HOST).")
    password = settings.smtp_password.get_secret_value()
    try:
        await aiosmtplib.send(
            message,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_user or None,
            password=password or None,
            use_tls=settings.smtp_port == 465,
            start_tls=None if settings.smtp_port != 465 else False,
            timeout=TIMEOUT,
        )
    except (aiosmtplib.SMTPException, OSError) as exc:
        raise DeliveryError(f"The mail server refused the message ({type(exc).__name__}).") from exc


async def send(channel: NotificationChannel, title: str, facts: list[dict[str, Any]]) -> None:
    if channel.kind == ChannelKind.email:
        await send_email(email_message(channel.target, title, facts))
    else:
        await send_webhook(channel, webhook_body(channel.format, title, facts))


async def deliver(
    db: AsyncSession,
    channel: NotificationChannel,
    title: str,
    facts: list[dict[str, Any]],
    alert_id: UUID | None,
    *,
    attempts: int = ATTEMPTS,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> NotificationDelivery:
    """Try to send, logging every attempt."""
    for attempt in range(1, attempts + 1):
        error = None
        try:
            await send(channel, title, facts)
        except DeliveryError as exc:
            error = redact_text(str(exc))[:500]
        row = NotificationDelivery(
            alert_id=alert_id,
            channel_id=channel.id,
            status=DeliveryStatus.failed if error else DeliveryStatus.sent,
            attempt=attempt,
            error=error,
            sent_at=utcnow(),
        )
        db.add(row)
        await db.commit()
        if error is None or attempt == attempts:
            return row
        await sleep(BACKOFF[min(attempt - 1, len(BACKOFF) - 1)])
    raise AssertionError("unreachable")


# --- Routing ----------------------------------------------------------------------


def routes(rule: NotificationRule, raised: Raised) -> bool:
    if raised.severity.rank < Severity(rule.min_severity).rank:
        return False
    return not rule.rule_keys or raised.rule_key in rule.rule_keys


class Notifier:
    """Routes raised alerts. During an alert storm a channel gets one digest instead."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.sent: dict[UUID, deque[float]] = defaultdict(deque)
        self.held: dict[UUID, list[UUID]] = defaultdict(list)
        self.tasks: set[asyncio.Task[None]] = set()

    def _over_limit(self, channel_id: UUID) -> bool:
        times, now = self.sent[channel_id], self.clock()
        while times and times[0] <= now - DIGEST_AFTER:
            times.popleft()
        if len(times) >= PER_MINUTE or self.held[channel_id]:
            return True
        times.append(now)
        return False

    async def handle(self, raised: list[Raised]) -> None:
        if not raised:
            return
        async with session_factory()() as db:
            rows = await db.execute(
                select(NotificationRule, NotificationChannel)
                .join(NotificationChannel, NotificationChannel.id == NotificationRule.channel_id)
                .where(NotificationChannel.enabled)
            )
            pairs = [(rule, channel) for rule, channel in rows]
        for item in raised:
            targets = {c.id for rule, c in pairs if routes(rule, item)}
            for channel_id in targets:
                if self._over_limit(channel_id):
                    self.held[channel_id].append(item.alert_id)
                else:
                    self._start(channel_id, [item.alert_id], item.escalated)

    async def flush(self) -> None:
        """Send digests for channels that have been quiet long enough."""
        now = self.clock()
        for channel_id, alert_ids in list(self.held.items()):
            times = self.sent[channel_id]
            while times and times[0] <= now - DIGEST_AFTER:
                times.popleft()
            if alert_ids and len(times) < PER_MINUTE:
                del self.held[channel_id]
                times.append(now)
                self._start(channel_id, alert_ids, False)

    def _start(self, channel_id: UUID, alert_ids: list[UUID], escalated: bool) -> None:
        # A slow mail server must never hold up detection.
        task = asyncio.create_task(self._send(channel_id, alert_ids, escalated))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def _send(self, channel_id: UUID, alert_ids: list[UUID], escalated: bool) -> None:
        try:
            async with session_factory()() as db:
                channel = await db.get(NotificationChannel, channel_id)
                alerts = list(await db.scalars(select(Alert).where(Alert.id.in_(alert_ids))))
                if channel is None or not alerts:
                    return
                first = alerts[0]
                title = f"{str(first.severity).capitalize()}: {first.title}"
                if escalated:
                    title = f"Now {first.severity}: {first.title}"
                if len(alerts) > 1:
                    title = f"{len(alerts)} new SecureWatch alerts"
                facts = [alert_facts(a) for a in alerts[:20]]
                await deliver(db, channel, title, facts, first.id if len(alerts) == 1 else None)
        except Exception:
            log.exception("notification failed")

    async def drain(self) -> None:
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)
