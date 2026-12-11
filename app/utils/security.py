"""Password hashing and JWT helpers."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import bcrypt
import jwt

from app.config import settings

TokenType = Literal["access", "refresh"]
MAX_PASSWORD_BYTES = 72


class TokenError(Exception):
    """Invalid or expired JWT."""


def hash_password(password: str) -> str:
    encoded = password.encode("utf-8")
    if len(encoded) > MAX_PASSWORD_BYTES:
        raise ValueError("Password must be at most 72 bytes")
    return bcrypt.hashpw(encoded, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def _create_token(
    user_id: str,
    token_type: TokenType,
    expires_delta: timedelta,
    token_version: int,
    extra: dict[str, Any] | None = None,
) -> tuple[str, str, int]:
    now = datetime.now(UTC)
    jti = str(uuid.uuid4())
    payload: dict[str, Any] = {
        "sub": user_id,
        "type": token_type,
        "jti": jti,
        "ver": token_version,
        "iat": now,
        "exp": now + expires_delta,
    }
    if extra:
        payload.update(extra)
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token, jti, int(expires_delta.total_seconds())


def create_access_token(user_id: str, role: str, token_version: int = 0) -> str:
    token, _jti, _ttl = _create_token(
        user_id,
        "access",
        timedelta(minutes=settings.access_token_expire_minutes),
        token_version,
        {"role": role},
    )
    return token


def create_refresh_token(user_id: str, token_version: int = 0) -> tuple[str, str, int]:
    return _create_token(
        user_id,
        "refresh",
        timedelta(days=settings.refresh_token_expire_days),
        token_version,
    )


def decode_token(token: str, expected_type: TokenType | None = None) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token, settings.secret_key, algorithms=[settings.jwt_algorithm]
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("Token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError("Invalid token") from exc

    if expected_type is not None and payload.get("type") != expected_type:
        raise TokenError(f"Expected a {expected_type} token")

    if not payload.get("sub") or not payload.get("jti"):
        raise TokenError("Malformed token payload")

    return payload


def token_ttl_seconds(payload: dict[str, Any]) -> int:
    exp = payload.get("exp")
    if not isinstance(exp, (int, float)):
        return 0
    return max(0, int(exp - datetime.now(UTC).timestamp()))
