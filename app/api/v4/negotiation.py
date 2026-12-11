from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.case import Case
from app.models.user import User
from app.schemas.negotiation import (
    EmailMessageRead,
    EmailThreadRead,
    NegotiationApproveRequest,
    NegotiationStartRequest,
)
from app.services.negotiation_service import (
    approve_reply,
    get_thread_for_case,
    list_messages,
    start_negotiation,
)
from app.utils.errors import NotFoundError

router = APIRouter(prefix="/cases/{case_id}/negotiation", tags=["v4-negotiation"])


@router.post("/start", response_model=EmailThreadRead, status_code=201)
async def start(
    case_id: uuid.UUID,
    payload: NegotiationStartRequest | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> EmailThreadRead:
    guardrails = payload.guardrails.model_dump() if payload and payload.guardrails else None
    thread = await start_negotiation(
        session, case_id=case_id, user_id=user.id, guardrails=guardrails
    )
    return EmailThreadRead.model_validate(thread)


@router.get("/thread", response_model=EmailThreadRead)
async def get_thread(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> EmailThreadRead:
    thread = await get_thread_for_case(session, case_id)
    if thread is None:
        raise NotFoundError("Thread not found")
    case_check = await session.get(Case, case_id)
    if case_check is None or case_check.user_id != user.id:
        raise NotFoundError("Thread not found")
    return EmailThreadRead.model_validate(thread)


@router.get("/messages", response_model=list[EmailMessageRead])
async def messages(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[EmailMessageRead]:
    thread = await get_thread_for_case(session, case_id)
    if thread is None:
        raise NotFoundError("Thread not found")
    case_check = await session.get(Case, case_id)
    if case_check is None or case_check.user_id != user.id:
        raise NotFoundError("Thread not found")
    rows = await list_messages(session, thread.id)
    return [EmailMessageRead.model_validate(r) for r in rows]


@router.post("/approve", response_model=EmailMessageRead)
async def approve(
    case_id: uuid.UUID,
    payload: NegotiationApproveRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> EmailMessageRead:
    thread = await get_thread_for_case(session, case_id)
    if thread is None:
        raise NotFoundError("Thread not found")
    msg = await approve_reply(
        session, thread_id=thread.id, message_id=payload.message_id, user_id=user.id
    )
    return EmailMessageRead.model_validate(msg)
