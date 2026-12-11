"""Authentication endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip, get_current_user, get_token_payload
from app.database import get_db
from app.models.enums import AuditAction
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.user import (
    LogoutRequest,
    RefreshRequest,
    TokenPair,
    UserLogin,
    UserRead,
    UserRegister,
)
from app.services import auth_service
from app.services.audit_service import record_audit

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(
    payload: UserRegister,
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> User:
    user = await auth_service.register_user(
        session, payload, ip_address=client_ip(request)
    )
    await session.commit()
    await session.refresh(user)
    return user


@router.post("/login", response_model=TokenPair)
async def login(
    payload: UserLogin,
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> TokenPair:
    user = await auth_service.authenticate_user(session, payload.email, payload.password)
    await record_audit(
        session,
        AuditAction.USER_LOGIN,
        user_id=user.id,
        ip_address=client_ip(request),
    )
    await session.commit()
    return auth_service.issue_tokens(user)


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    payload: RefreshRequest,
    session: AsyncSession = Depends(get_db),
) -> TokenPair:
    _user, tokens = await auth_service.refresh_session(session, payload.refresh_token)
    await session.commit()
    return tokens


@router.post("/logout", response_model=MessageResponse)
async def logout(
    payload: LogoutRequest,
    request: Request,
    user: User = Depends(get_current_user),
    token_payload: dict[str, Any] = Depends(get_token_payload),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await auth_service.logout_session(
        session,
        user,
        token_payload,
        payload.refresh_token,
        ip_address=client_ip(request),
    )
    await session.commit()
    return MessageResponse(message="Logged out")


@router.get("/me", response_model=UserRead)
async def me(user: User = Depends(get_current_user)) -> User:
    return user
