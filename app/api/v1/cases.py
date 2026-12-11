"""Case management endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip, get_current_user
from app.database import get_db
from app.models.case import Case
from app.models.enums import CaseStatus
from app.models.user import User
from app.schemas.case import (
    CaseCreate,
    CaseDetail,
    CaseSummary,
    CaseTransitionRequest,
    CaseTransitionResponse,
    CaseUpdate,
)
from app.schemas.common import MessageResponse, Page
from app.schemas.document import DocumentRead
from app.services import case_service

router = APIRouter(prefix="/cases", tags=["cases"])


def _case_detail(case: Case) -> CaseDetail:
    detail = CaseDetail.model_validate(case)
    detail.documents = [
        DocumentRead.model_validate(document)
        for document in sorted(case.documents, key=lambda d: d.created_at)
        if document.deleted_at is None
    ]
    return detail


@router.post("", response_model=CaseDetail, status_code=status.HTTP_201_CREATED)
async def create_case(
    payload: CaseCreate,
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> CaseDetail:
    case = await case_service.create_case(
        session, user, payload, ip_address=client_ip(request)
    )
    await session.commit()
    case = await case_service.get_case_for_user(session, case.id, user)
    return _case_detail(case)


@router.get("", response_model=Page[CaseSummary])
async def list_cases(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    case_status: CaseStatus | None = Query(default=None, alias="status"),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Page[CaseSummary]:
    cases, total = await case_service.list_cases(
        session, user, page=page, per_page=per_page, status=case_status
    )
    return Page[CaseSummary](
        items=[CaseSummary.model_validate(case) for case in cases],
        total=total,
        page=page,
        per_page=per_page,
    )


@router.get("/{case_id}", response_model=CaseDetail)
async def get_case(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> CaseDetail:
    case = await case_service.get_case_for_user(session, case_id, user)
    return _case_detail(case)


@router.patch("/{case_id}", response_model=CaseDetail)
async def update_case(
    case_id: uuid.UUID,
    payload: CaseUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> CaseDetail:
    case = await case_service.get_case_for_user(session, case_id, user)
    await case_service.update_case(
        session, case, payload, actor=user, ip_address=client_ip(request)
    )
    await session.commit()
    case = await case_service.get_case_for_user(session, case_id, user)
    return _case_detail(case)


@router.delete("/{case_id}", response_model=MessageResponse)
async def delete_case(
    case_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    case = await case_service.get_case_for_user(session, case_id, user)
    await case_service.soft_delete_case(
        session, case, actor=user, ip_address=client_ip(request)
    )
    await session.commit()
    return MessageResponse(message="Case deleted")


@router.post("/{case_id}/transition", response_model=CaseTransitionResponse)
async def transition_case(
    case_id: uuid.UUID,
    payload: CaseTransitionRequest,
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> CaseTransitionResponse:
    case = await case_service.get_case_for_user(session, case_id, user)
    await case_service.transition_case(
        session,
        case,
        payload.status,
        actor_id=user.id,
        ip_address=client_ip(request),
        note=payload.note,
        enforce_user_rules=True,
    )
    await session.commit()
    await session.refresh(case, attribute_names=["updated_at"])
    return CaseTransitionResponse(
        id=case.id, status=CaseStatus(case.status), updated_at=case.updated_at
    )
