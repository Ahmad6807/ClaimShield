"""V3 private-storage presigned URL endpoint.

PDFs stay in a private S3 bucket. The only way out is a short-lived URL that
Lob (or an authenticated download) can fetch.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip, get_current_user
from app.config import settings
from app.database import get_db
from app.models.court_form import GeneratedCourtForm
from app.models.document import Document
from app.models.enums import AuditAction
from app.models.generated_letter import GeneratedLetter
from app.models.user import User
from app.services import case_service
from app.services.audit_service import record_audit
from app.services.storage_service import get_storage
from app.utils.errors import ConflictError, NotFoundError, UnprocessableError

router = APIRouter(tags=["v3-storage"])

ARTIFACTS = {"document", "court_form", "letter"}


@router.get("/storage/presigned-url/{document_id}")
async def presigned_url(
    document_id: uuid.UUID,
    request: Request,
    artifact: str = Query(default="document", pattern="^(document|court_form|letter)$"),
    expires_in: int | None = Query(default=None, ge=60, le=86400),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    if artifact not in ARTIFACTS:
        raise UnprocessableError("Unsupported artifact type")

    key: str | None = None
    case_id: uuid.UUID | None = None
    if artifact == "document":
        document = await session.get(Document, document_id)
        if document is None or document.deleted_at is not None:
            raise NotFoundError("Document not found")
        await case_service.get_case_for_user(session, document.case_id, user)
        key = document.s3_key
        case_id = document.case_id
    elif artifact == "court_form":
        form = await session.get(GeneratedCourtForm, document_id)
        if form is None:
            raise NotFoundError("Court form not found")
        await case_service.get_case_for_user(session, form.case_id, user)
        if not form.s3_key:
            raise ConflictError("This court form has not finished generating")
        key = form.s3_key
        case_id = form.case_id
    else:
        letter = await session.get(GeneratedLetter, document_id)
        if letter is None:
            raise NotFoundError("Letter not found")
        await case_service.get_case_for_user(session, letter.case_id, user)
        if not letter.pdf_s3_key:
            raise ConflictError("This letter has no stored PDF")
        key = letter.pdf_s3_key
        case_id = letter.case_id

    ttl = expires_in or settings.s3_presign_ttl_seconds
    url = await get_storage().presigned_url(key, expires_in=ttl)
    if not url:
        raise ConflictError(
            "Presigned URLs require S3 storage; local development storage is "
            "only readable through the API"
        )
    expires_at = datetime.now(UTC) + timedelta(seconds=ttl)
    await record_audit(
        session,
        AuditAction.STORAGE_PRESIGNED_URL_ISSUED,
        user_id=user.id,
        case_id=case_id,
        ip_address=client_ip(request),
        metadata={"artifact": artifact, "artifact_id": str(document_id), "ttl": ttl},
    )
    await session.commit()
    return {
        "artifact": artifact,
        "artifact_id": str(document_id),
        "url": url,
        "expires_in": ttl,
        "expires_at": expires_at.isoformat(),
    }
