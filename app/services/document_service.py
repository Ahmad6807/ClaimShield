"""Document upload and asynchronous processing pipeline."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.case import Case
from app.models.document import Document
from app.models.enums import AuditAction, CaseStatus, DocumentType
from app.models.user import User
from app.services import case_service, ocr_service
from app.services.audit_service import record_audit
from app.services.ocr_service import OCRResult
from app.services.pii_redactor import redact_pii
from app.services.storage_service import get_storage
from app.utils.errors import (
    ConflictError,
    DocumentProcessingError,
    NotFoundError,
    PayloadTooLargeError,
    UnprocessableError,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)

UPLOAD_TYPES = {DocumentType.RECEIPT, DocumentType.DENIAL_LETTER}

_EXT_BY_MIME = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/tiff": ".tiff",
    "image/webp": ".webp",
    "text/plain": ".txt",
}


def _storage_key(case_id: uuid.UUID, filename: str, mime_type: str) -> str:
    suffix = Path(filename).suffix.lower()
    if not suffix or len(suffix) > 10 or not suffix[1:].isalnum():
        suffix = _EXT_BY_MIME.get(mime_type, ".bin")
    return f"cases/{case_id}/{uuid.uuid4().hex}{suffix}"


def ensure_uploadable(case: Case) -> None:
    status = CaseStatus(case.status)
    if status in case_service.LOCKED_STATUSES:
        raise ConflictError("This case is locked and cannot accept new documents")


async def create_document(
    session: AsyncSession,
    case: Case,
    user: User,
    *,
    document_type: DocumentType,
    filename: str,
    mime_type: str,
    data: bytes,
    ip_address: str | None = None,
) -> Document:
    if document_type not in UPLOAD_TYPES:
        raise UnprocessableError("Only receipt and denial-letter uploads are accepted")
    ensure_uploadable(case)

    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise PayloadTooLargeError(
            f"File exceeds the {settings.max_upload_size_mb} MB upload limit"
        )
    if not data:
        raise UnprocessableError("Uploaded file is empty")

    storage = get_storage()
    key = _storage_key(case.id, filename, mime_type)
    try:
        url = await storage.save(key, data, mime_type)
    except Exception:
        logger.exception("document_storage_failed", case_id=str(case.id))
        raise

    document = Document(
        case_id=case.id,
        document_type=document_type.value,
        s3_url=url,
        s3_key=key,
        sha256=hashlib.sha256(data).hexdigest(),
        file_name=filename,
        file_size=len(data),
        mime_type=mime_type,
        is_processed=False,
    )
    session.add(document)
    try:
        await session.flush()
        await record_audit(
            session,
            AuditAction.DOCUMENT_UPLOADED,
            user_id=user.id,
            case_id=case.id,
            ip_address=ip_address,
            metadata={
                "document_id": str(document.id),
                "document_type": document_type.value,
                "file_name": filename,
                "file_size": len(data),
                "sha256": document.sha256,
            },
        )

        current = CaseStatus(case.status)
        if current in {CaseStatus.DRAFT, CaseStatus.READY_FOR_REVIEW}:
            await case_service.transition_case(
                session,
                case,
                CaseStatus.PROCESSING_DOCS,
                actor_id=user.id,
                ip_address=ip_address,
                note="document uploaded",
                enforce_user_rules=False,
            )
        await session.flush()
    except Exception:
        await session.rollback()
        await storage.delete(key)
        raise

    return document


async def get_document_for_user(
    session: AsyncSession,
    document_id: uuid.UUID,
    user: User,
) -> tuple[Document, Case]:
    document = await session.get(Document, document_id)
    if document is None or document.deleted_at is not None:
        raise NotFoundError("Document not found")
    case = await case_service.get_case_for_user(session, document.case_id, user)
    return document, case


async def _advance_case_if_ready(session: AsyncSession, case_id: uuid.UUID) -> None:
    # Lock the case row so concurrent document completions cannot both try to
    # advance the state machine.
    case = (
        await session.execute(select(Case).where(Case.id == case_id).with_for_update())
    ).scalar_one_or_none()
    if case is None or case.deleted_at is not None:
        return
    if CaseStatus(case.status) != CaseStatus.PROCESSING_DOCS:
        return

    remaining = (
        await session.execute(
            select(func.count())
            .select_from(Document)
            .where(
                Document.case_id == case_id,
                Document.deleted_at.is_(None),
                Document.is_processed.is_(False),
                Document.processing_error.is_(None),
            )
        )
    ).scalar_one()
    if remaining:
        return

    await case_service.transition_case(
        session,
        case,
        CaseStatus.READY_FOR_REVIEW,
        actor_id=None,
        note="all documents processed",
        enforce_user_rules=False,
    )


async def process_document_pipeline(
    session: AsyncSession, document_id: uuid.UUID
) -> None:
    """Extract and redact text for one document, then advance the case.

    Idempotent: completed documents return immediately. Success and failure are
    both persisted, and failures are re-raised so Celery can retry.
    """

    document = await session.get(Document, document_id)
    if document is None or document.deleted_at is not None:
        return
    if document.is_processed:
        return

    case_id = document.case_id
    case = await session.get(Case, case_id)
    if case is None or case.deleted_at is not None:
        return

    try:
        storage = get_storage()
        data = await storage.load(document.s3_key)

        s3_bucket = settings.s3_bucket_name if settings.storage_backend == "s3" else None
        result: OCRResult = await ocr_service.extract_text_async(
            data,
            document.mime_type or "application/octet-stream",
            s3_bucket=s3_bucket,
            s3_key=document.s3_key if s3_bucket else None,
        )
        text = result.text.strip()
        if not text:
            raise DocumentProcessingError("No readable text was found in the document")

        document.extracted_text = redact_pii(text)
        document.ocr_confidence = result.confidence
        document.ocr_provider = result.provider
        document.is_processed = True
        document.processing_error = None
        await session.flush()

        await record_audit(
            session,
            AuditAction.DOCUMENT_PROCESSED,
            user_id=case.user_id,
            case_id=case.id,
            metadata={
                "document_id": str(document.id),
                "document_type": document.document_type,
                "ocr_provider": result.provider,
                "ocr_confidence": round(result.confidence, 4),
            },
        )
        await _advance_case_if_ready(session, case.id)
        await session.commit()
        logger.info(
            "document_processed",
            document_id=str(document.id),
            case_id=str(case.id),
            provider=result.provider,
        )
    except Exception as exc:
        await session.rollback()
        safe_message = (
            str(exc)
            if isinstance(exc, DocumentProcessingError)
            else "Document processing failed. Please retry or contact support."
        )
        logger.error(
            "document_processing_failed",
            document_id=str(document_id),
            error=str(exc),
            exc_info=True,
        )
        await _record_processing_failure(session, document_id, safe_message)
        # If the other documents are all processed, a failed optional upload
        # should not leave the case stuck in PROCESSING_DOCS.
        try:
            await _advance_case_if_ready(session, case_id)
            await session.commit()
        except ConflictError:
            await session.rollback()
        except Exception:  # pragma: no cover - defensive
            await session.rollback()
            logger.exception(
                "failed_document_case_advance_error", document_id=str(document_id)
            )
        raise


async def _record_processing_failure(
    session: AsyncSession, document_id: uuid.UUID, message: str
) -> None:
    document = await session.get(Document, document_id)
    if document is None:
        return
    document.processing_error = message[:2000]
    document.is_processed = False
    case = await session.get(Case, document.case_id)
    await record_audit(
        session,
        AuditAction.DOCUMENT_PROCESSING_FAILED,
        user_id=case.user_id if case else None,
        case_id=document.case_id,
        metadata={"document_id": str(document_id), "error": message[:500]},
    )
    await session.commit()
