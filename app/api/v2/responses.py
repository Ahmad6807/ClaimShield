"""V2 inbound company-response endpoints."""

from __future__ import annotations

import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Request,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip, get_current_user, require_admin
from app.config import settings
from app.database import get_db
from app.models.response import ResponseAnalysis
from app.models.user import User
from app.schemas.response import (
    CompanyResponseRead,
    ResponseAnalysisRead,
    ResponseUploadResponse,
    ReviewRequest,
)
from app.services import case_service, response_service
from app.tasks.dispatch import enqueue_response_analysis
from app.utils.errors import (
    NotFoundError,
    PayloadTooLargeError,
    UnprocessableError,
)
from app.utils.validators import sanitize_filename, validate_upload_signature

router = APIRouter(tags=["v2-responses"])

_CONTENT_TYPE_ALIASES = {
    "image/jpg": "image/jpeg",
    "image/tif": "image/tiff",
    "image/x-tiff": "image/tiff",
}


def _normalize_mime(raw: str | None) -> str:
    value = (raw or "").split(";")[0].strip().lower()
    return _CONTENT_TYPE_ALIASES.get(value, value)


async def _read_limited(file: UploadFile) -> bytes:
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise PayloadTooLargeError(
                f"File exceeds the {settings.max_upload_size_mb} MB upload limit"
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post(
    "/cases/{case_id}/responses",
    response_model=ResponseUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_response(
    case_id: uuid.UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    case = await case_service.get_case_for_user(session, case_id, user)
    mime_type = _normalize_mime(file.content_type)
    if mime_type not in settings.allowed_mime_types:
        raise UnprocessableError(
            "Unsupported file type. Allowed: PDF, PNG, JPEG, TIFF, WebP, plain text."
        )
    data = await _read_limited(file)
    validate_upload_signature(data, mime_type)
    filename = sanitize_filename(file.filename)

    response, document = await response_service.create_response(
        session,
        case,
        user,
        filename=filename,
        mime_type=mime_type,
        data=data,
        ip_address=client_ip(request),
    )
    await session.commit()
    task_id = enqueue_response_analysis(response.id, background_tasks)
    return ResponseUploadResponse(
        id=response.id,
        case_id=case.id,
        document_id=document.id,
        task_id=task_id,
        status="PENDING",
    )


@router.get(
    "/cases/{case_id}/responses",
    response_model=list[CompanyResponseRead],
)
async def list_responses(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    await case_service.get_case_for_user(session, case_id, user)
    return await response_service.list_responses(session, case_id)


@router.get(
    "/cases/{case_id}/responses/{response_id}",
    response_model=CompanyResponseRead,
)
async def get_response(
    case_id: uuid.UUID,
    response_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    return await response_service.get_response_for_user(
        session, case_id, response_id, user
    )


@router.get(
    "/cases/{case_id}/responses/{response_id}/strategy",
    response_model=ResponseAnalysisRead,
)
async def get_strategy(
    case_id: uuid.UUID,
    response_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    await response_service.get_response_for_user(session, case_id, response_id, user)
    analysis = await response_service.latest_analysis(session, response_id)
    if analysis is None:
        raise NotFoundError("This response has not been analyzed yet")
    return analysis


@router.post(
    "/admin/responses/{response_id}/analyses/{analysis_id}/review",
    response_model=ResponseAnalysisRead,
)
async def review_analysis(
    response_id: uuid.UUID,
    analysis_id: uuid.UUID,
    payload: ReviewRequest,
    request: Request,
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
):
    existing = await session.get(ResponseAnalysis, analysis_id)
    if existing is None or existing.company_response_id != response_id:
        raise NotFoundError("Analysis not found")
    analysis = await response_service.review_analysis(
        session,
        analysis_id,
        status=payload.status,
        admin=admin,
        note=payload.note,
        ip_address=client_ip(request),
    )
    await session.commit()
    await session.refresh(analysis)
    return analysis
