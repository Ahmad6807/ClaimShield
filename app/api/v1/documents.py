"""Document upload and retrieval endpoints."""

from __future__ import annotations

import io
import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip, get_current_user
from app.config import settings
from app.database import get_db
from app.models.document import Document
from app.models.enums import AuditAction, DocumentType
from app.models.user import User
from app.schemas.common import Page
from app.schemas.document import DocumentRead, DocumentUploadResponse
from app.services import case_service, document_service
from app.services.audit_service import record_audit
from app.services.document_service import UPLOAD_TYPES
from app.services.storage_service import get_storage
from app.tasks.dispatch import enqueue_document_processing
from app.utils.errors import NotFoundError, PayloadTooLargeError, UnprocessableError
from app.utils.validators import sanitize_filename, validate_upload_signature

router = APIRouter(prefix="/cases/{case_id}/documents", tags=["documents"])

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
    "", response_model=DocumentUploadResponse, status_code=status.HTTP_202_ACCEPTED
)
async def upload_document(
    case_id: uuid.UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    document_type: DocumentType = Form(...),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> DocumentUploadResponse:
    case = await case_service.get_case_for_user(session, case_id, user)
    if document_type not in UPLOAD_TYPES:
        raise UnprocessableError(
            "document_type must be RECEIPT or DENIAL_LETTER"
        )

    mime_type = _normalize_mime(file.content_type)
    if mime_type not in settings.allowed_mime_types:
        raise UnprocessableError(
            "Unsupported file type. Allowed: PDF, PNG, JPEG, TIFF, WebP, plain text."
        )

    data = await _read_limited(file)
    validate_upload_signature(data, mime_type)
    filename = sanitize_filename(file.filename)

    document = await document_service.create_document(
        session,
        case,
        user,
        document_type=document_type,
        filename=filename,
        mime_type=mime_type,
        data=data,
        ip_address=client_ip(request),
    )
    await session.commit()

    task_id = enqueue_document_processing(document.id, background_tasks)
    return DocumentUploadResponse(
        id=document.id,
        case_id=document.case_id,
        document_type=document_type,
        task_id=task_id,
        status="PENDING",
    )


@router.get("", response_model=Page[DocumentRead])
async def list_documents(
    case_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Page[DocumentRead]:
    await case_service.get_case_for_user(session, case_id, user)
    conditions = [Document.case_id == case_id, Document.deleted_at.is_(None)]
    total = (
        await session.execute(
            select(func.count()).select_from(Document).where(*conditions)
        )
    ).scalar_one()
    result = await session.execute(
        select(Document)
        .where(*conditions)
        .order_by(Document.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    return Page[DocumentRead](
        items=[DocumentRead.model_validate(doc) for doc in result.scalars().all()],
        total=int(total),
        page=page,
        per_page=per_page,
    )


@router.get("/{document_id}", response_model=DocumentRead)
async def get_document(
    case_id: uuid.UUID,
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Document:
    document, _case = await document_service.get_document_for_user(
        session, document_id, user
    )
    if document.case_id != case_id:
        raise NotFoundError("Document not found")
    return document


@router.get("/{document_id}/download")
async def download_document(
    case_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    document, _case = await document_service.get_document_for_user(
        session, document_id, user
    )
    if document.case_id != case_id:
        raise NotFoundError("Document not found")

    data = await get_storage().load(document.s3_key)
    await record_audit(
        session,
        AuditAction.DOCUMENT_DOWNLOADED,
        user_id=user.id,
        case_id=document.case_id,
        ip_address=client_ip(request),
        metadata={"document_id": str(document.id)},
    )
    await session.commit()

    filename = sanitize_filename(document.file_name or f"{document.id}.bin")
    return StreamingResponse(
        io.BytesIO(data),
        media_type=document.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(data)),
        },
    )
