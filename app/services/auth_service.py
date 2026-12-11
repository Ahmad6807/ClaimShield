"""Authentication service."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.enums import AuditAction, UserRole
from app.models.user import User
from app.redis_client import is_token_revoked, revoke_token
from app.schemas.user import TokenPair, UserRegister
from app.services.audit_service import record_audit
from app.utils.errors import ConflictError, UnauthorizedError
from app.utils.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    token_ttl_seconds,
    verify_password,
)


def _normalize_email(email: str) -> str:
    return email.strip().lower()


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    result = await session.execute(
        select(User).where(User.email == _normalize_email(email))
    )
    return result.scalar_one_or_none()


async def register_user(
    session: AsyncSession,
    payload: UserRegister,
    *,
    ip_address: str | None = None,
) -> User:
    email = _normalize_email(payload.email)
    if await get_user_by_email(session, email):
        raise ConflictError("An account with this email already exists")

    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        state_jurisdiction=payload.state_jurisdiction,
        phone=payload.phone,
        role=UserRole.USER.value,
        token_version=0,
    )
    session.add(user)
    await session.flush()
    await record_audit(
        session,
        AuditAction.USER_REGISTERED,
        user_id=user.id,
        ip_address=ip_address,
    )
    return user


def issue_tokens(user: User) -> TokenPair:
    access = create_access_token(str(user.id), user.role, user.token_version)
    refresh, _jti, _ttl = create_refresh_token(str(user.id), user.token_version)
    return TokenPair(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_expire_minutes * 60,
    )


async def authenticate_user(
    session: AsyncSession, email: str, password: str
) -> User:
    user = await get_user_by_email(session, email)
    # Do not reveal whether the email exists.
    if user is None or user.deleted_at is not None or not user.is_active:
        raise UnauthorizedError("Invalid email or password")
    if not verify_password(password, user.password_hash):
        raise UnauthorizedError("Invalid email or password")
    return user


async def refresh_session(
    session: AsyncSession, refresh_token: str
) -> tuple[User, TokenPair]:
    try:
        payload = decode_token(refresh_token, expected_type="refresh")
    except TokenError as exc:
        raise UnauthorizedError(str(exc)) from exc

    if await is_token_revoked(str(payload["jti"])):
        raise UnauthorizedError("Refresh token has been revoked")

    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise UnauthorizedError("Invalid token subject") from exc

    user = await session.get(User, user_id)
    if user is None or user.deleted_at is not None or not user.is_active:
        raise UnauthorizedError("Account is not available")
    if int(payload.get("ver", -1)) != user.token_version:
        raise UnauthorizedError("Token is no longer valid")

    # Rotate: the old refresh token is denylisted when Redis is available.
    await revoke_token(str(payload["jti"]), token_ttl_seconds(payload))
    return user, issue_tokens(user)


async def logout_session(
    session: AsyncSession,
    user: User,
    access_payload: dict[str, Any],
    refresh_token: str | None,
    *,
    ip_address: str | None = None,
) -> None:
    # Bumping the token version invalidates every outstanding token for the
    # account without depending on Redis availability.
    user.token_version += 1
    await session.flush()

    await revoke_token(str(access_payload["jti"]), token_ttl_seconds(access_payload))
    if refresh_token:
        try:
            refresh_payload = decode_token(refresh_token, expected_type="refresh")
        except TokenError:
            refresh_payload = None
        if refresh_payload and str(refresh_payload.get("sub")) == str(user.id):
            await revoke_token(
                str(refresh_payload["jti"]), token_ttl_seconds(refresh_payload)
            )

    await record_audit(
        session,
        AuditAction.USER_LOGGED_OUT,
        user_id=user.id,
        ip_address=ip_address,
    )
