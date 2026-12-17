"""Passwords (Argon2id), short-lived JWT access tokens and rotated, revocable refresh tokens.

Only a SHA-256 hash of each refresh token is stored. Every access token names its session (`sid`), and every
protected request checks that the session is still open, so sign-out takes effect immediately (FR01).
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

_hasher = PasswordHasher()  # Argon2id with the library's current recommended parameters
# A real hash of a random password, used when the email is unknown so both paths take the same time
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))
_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def now() -> datetime:
    return datetime.now(UTC)


def create_access_token(user_id: uuid.UUID, role: str, session_id: uuid.UUID) -> tuple[str, int]:
    s = get_settings()
    issued = now()
    seconds = s.access_token_minutes * 60
    claims = {
        "sub": str(user_id),
        "role": role,
        "sid": str(session_id),
        "type": "access",
        "iat": issued,
        "exp": issued + timedelta(seconds=seconds),
    }
    return jwt.encode(claims, s.jwt_secret, algorithm=_ALGORITHM), seconds


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=[_ALGORITHM],
            options={"require": ["sub", "sid", "exp", "type"]},
        )
    except jwt.PyJWTError:
        return None
    return claims if claims.get("type") == "access" else None


def new_refresh_token() -> tuple[str, str, datetime]:
    """Return (token for the client, hash to store, expiry)."""
    token = secrets.token_urlsafe(48)
    return token, refresh_hash(token), now() + timedelta(days=get_settings().refresh_token_days)


def refresh_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
