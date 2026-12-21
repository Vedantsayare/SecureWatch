"""Password hashing, tokens, CSRF, TOTP and encryption at rest."""

import base64
import hashlib
import hmac
import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any

import jwt
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=7)
MFA_TOKEN_TTL = timedelta(minutes=5)
TOTP_STEP = 30

ACCESS_COOKIE = "sw_access"
REFRESH_COOKIE = "sw_refresh"
CSRF_COOKIE = "sw_csrf"
CSRF_HEADER = "X-CSRF-Token"
REFRESH_PATH = "/api/v1/auth"

_hasher = PasswordHasher()  # Argon2id, RFC 9106 low-memory profile


# --- Passwords --------------------------------------------------------------


def hash_password(password: str) -> str:
    return _hasher.hash(password)


@lru_cache
def _dummy_hash() -> str:
    return _hasher.hash(secrets.token_urlsafe(24))


def verify_password(password: str, password_hash: str | None) -> bool:
    """Verify a password. Unknown users cost the same as known ones."""
    try:
        matches = _hasher.verify(password_hash or _dummy_hash(), password)
    except (VerificationError, InvalidHashError):
        return False
    return matches and password_hash is not None


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


# --- Signed tokens ----------------------------------------------------------


def _encode(claims: dict[str, Any], ttl: timedelta) -> str:
    now = datetime.now(UTC)
    payload = {**claims, "iat": now, "exp": now + ttl}
    return jwt.encode(payload, get_settings().jwt_secret.get_secret_value(), algorithm="HS256")


def _decode(token: str, purpose: str) -> dict[str, Any] | None:
    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            options={"require": ["exp", "iat", "sub", "use"]},
        )
    except jwt.PyJWTError:
        return None
    return claims if claims["use"] == purpose else None


def create_access_token(user_id: uuid.UUID, session_id: uuid.UUID) -> str:
    return _encode({"sub": str(user_id), "sid": str(session_id), "use": "access"}, ACCESS_TTL)


def read_access_token(token: str) -> uuid.UUID | None:
    claims = _decode(token, "access")
    try:
        return uuid.UUID(claims["sid"]) if claims else None
    except (KeyError, ValueError):
        return None


def create_mfa_token(user_id: uuid.UUID) -> str:
    """Proves the password step succeeded. Grants nothing by itself."""
    return _encode({"sub": str(user_id), "use": "mfa"}, MFA_TOKEN_TTL)


def read_mfa_token(token: str) -> uuid.UUID | None:
    claims = _decode(token, "mfa")
    try:
        return uuid.UUID(claims["sub"]) if claims else None
    except ValueError:
        return None


# --- Refresh tokens and API keys (high entropy, so a plain digest is enough) ---


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def new_refresh_token(session_id: uuid.UUID) -> str:
    return f"{session_id}.{secrets.token_urlsafe(32)}"


def refresh_session_id(token: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(token.partition(".")[0])
    except ValueError:
        return None


def new_api_key() -> tuple[str, str]:
    """Return (full key, public prefix)."""
    prefix = f"sw_{secrets.token_hex(4)}"
    return f"{prefix}.{secrets.token_urlsafe(32)}", prefix


# --- CSRF: double submit, bound to the session --------------------------------


def _csrf_mac(session_id: uuid.UUID, nonce: str) -> str:
    key = get_settings().csrf_secret.get_secret_value().encode()
    return hmac.new(key, f"{session_id}:{nonce}".encode(), hashlib.sha256).hexdigest()


def create_csrf_token(session_id: uuid.UUID) -> str:
    nonce = secrets.token_urlsafe(16)
    return f"{nonce}.{_csrf_mac(session_id, nonce)}"


def csrf_valid(session_id: uuid.UUID, cookie: str | None, header: str | None) -> bool:
    if not cookie or not header or not hmac.compare_digest(cookie.encode(), header.encode()):
        return False
    nonce, _, mac = header.partition(".")
    return hmac.compare_digest(mac.encode(), _csrf_mac(session_id, nonce).encode())


# --- Encryption at rest -------------------------------------------------------


@lru_cache
def _fernet() -> Fernet:
    secret = get_settings().totp_encryption_key.get_secret_value().encode()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"securewatch:v1:" + secret).digest()))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise RuntimeError("Stored secret cannot be decrypted; was the key changed?") from exc


# --- TOTP ---------------------------------------------------------------------


def new_totp_secret() -> str:
    return pyotp.random_base32()


def totp_uri(secret: str, username: str) -> str:
    return str(pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name="SecureWatch"))


def match_totp(secret: str, code: str, last_step: int | None) -> int | None:
    """Return the matching time step, or None. Codes at or before last_step are replays."""
    totp = pyotp.TOTP(secret)
    current = int(time.time()) // TOTP_STEP
    for step in (current, current - 1, current + 1):
        if last_step is not None and step <= last_step:
            continue
        if hmac.compare_digest(totp.at(step * TOTP_STEP), code):
            return step
    return None
