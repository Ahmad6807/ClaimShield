from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.efiling import (
    EFilingSubmissionRead,
    EFilingSubmitRequest,
    EFilingValidateRequest,
)
from app.services.efiling_service import get_efiling_status, submit_efiling, validate_efiling

router = APIRouter(prefix="/cases/{case_id}/efile", tags=["v4-efiling"])


@router.post("/validate", response_model=EFilingSubmissionRead, status_code=201)
async def validate(
    case_id: uuid.UUID,
    payload: EFilingValidateRequest | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> EFilingSubmissionRead:
    doc_id = payload.document_id if payload else None
    sub = await validate_efiling(session, case_id=case_id, user_id=user.id, document_id=doc_id)
    return EFilingSubmissionRead.model_validate(sub)


@router.post("/submit", response_model=EFilingSubmissionRead, status_code=202)
async def submit(
    case_id: uuid.UUID,
    payload: EFilingSubmitRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> EFilingSubmissionRead:
    sub = await submit_efiling(session, submission_id=payload.submission_id, user_id=user.id)
    return EFilingSubmissionRead.model_validate(sub)


@router.get("/{submission_id}/status", response_model=EFilingSubmissionRead)
async def status(
    case_id: uuid.UUID,
    submission_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> EFilingSubmissionRead:
    sub = await get_efiling_status(session, submission_id=submission_id, user_id=user.id)
    return EFilingSubmissionRead.model_validate(sub)
