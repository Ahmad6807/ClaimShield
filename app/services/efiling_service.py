"""Court e-filing gateway service (V4)."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.integrations.efiling_client import EFilingClient
from app.models.case import Case
from app.models.document import Document
from app.models.efiling import EFilingSubmission
from app.models.enums import AuditAction, EFilingStatus
from app.services.audit_service import log_audit
from app.services.storage_service import get_storage
from app.utils.errors import NotFoundError
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _validate_case(case: Case) -> list[str]:
    errors: list[str] = []
    if not case.item_description:
        errors.append("item_description is required")
    if not case.company_name:
        errors.append("company_name is required")
    if not case.claim_amount:
        errors.append("claim_amount is required")
    if not case.zip_code:
        errors.append("zip_code is required")
    return errors


def build_metadata(case: Case, document: Document | None) -> dict[str, Any]:
    return {
        "case_id": str(case.id),
        "party": {"name": "Claimant", "role": "plaintiff"},
        "respondent": case.company_name,
        "document_code": "COMPLAINT",
        "claim_amount": str(case.claim_amount) if case.claim_amount is not None else None,
        "zip_code": case.zip_code,
        "document_id": str(document.id) if document else None,
    }


def convert_to_pdfa(pdf_bytes: bytes) -> tuple[bytes, bool]:
    """Convert a PDF to PDF/A-1b with Ghostscript when it is installed.

    Returns the converted bytes and True on success. When Ghostscript is not
    available or the conversion fails, returns the original bytes and False so
    the caller can flag the submission as not PDF/A compliant.
    """
    gs = shutil.which("gs") or shutil.which("gswin64c")
    if not gs:
        return pdf_bytes, False
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "input.pdf"
        target = Path(tmp) / "output.pdf"
        source.write_bytes(pdf_bytes)
        command = [
            gs,
            "-dPDFA=1",
            "-dBATCH",
            "-dNOPAUSE",
            "-sDEVICE=pdfwrite",
            "-dPDFACompatibilityPolicy=1",
            f"-sOutputFile={target}",
            str(source),
        ]
        try:
            result = subprocess.run(
                command, capture_output=True, timeout=60, check=False
            )
        except Exception as exc:  # pragma: no cover - depends on host tools
            logger.warning("gs_pdfa_conversion_failed", error=str(exc))
            return pdf_bytes, False
        if result.returncode != 0 or not target.exists():
            return pdf_bytes, False
        return target.read_bytes(), True


async def validate_efiling(
    session: AsyncSession,
    *,
    case_id: uuid.UUID,
    user_id: uuid.UUID,
    document_id: uuid.UUID | None = None,
) -> EFilingSubmission:
    case = await session.get(Case, case_id)
    if case is None or case.deleted_at is not None:
        raise NotFoundError("Case not found")
    if case.user_id != user_id:
        raise NotFoundError("Case not found")

    errors = _validate_case(case)
    document = None
    if document_id is not None:
        document = await session.get(Document, document_id)
        if document is None or document.case_id != case_id:
            raise NotFoundError("Document not found")

    status = EFilingStatus.VALIDATED.value if not errors else EFilingStatus.REJECTED.value
    submission = EFilingSubmission(
        case_id=case_id,
        document_id=document_id,
        status=status,
        metadata_payload=build_metadata(case, document),
        error="; ".join(errors) if errors else None,
    )
    session.add(submission)
    await session.flush()
    await log_audit(
        session,
        user_id=user_id,
        action=AuditAction.EFILING_VALIDATED,
        resource_type="efiling_submission",
        resource_id=submission.id,
        details={"errors": errors},
    )
    await session.commit()
    await session.refresh(submission)
    return submission


async def submit_efiling(
    session: AsyncSession,
    *,
    submission_id: uuid.UUID,
    user_id: uuid.UUID,
) -> EFilingSubmission:
    submission = await session.get(EFilingSubmission, submission_id)
    if submission is None:
        raise NotFoundError("Submission not found")
    case = await session.get(Case, submission.case_id)
    if case is None or case.user_id != user_id:
        raise NotFoundError("Submission not found")
    if submission.status not in (EFilingStatus.VALIDATED.value, EFilingStatus.REJECTED.value):
        # Already submitted; idempotent return.
        return submission

    # re-validate
    v_errors = _validate_case(case)
    if v_errors:
        submission.status = EFilingStatus.REJECTED.value
        submission.error = "; ".join(v_errors)
        await session.commit()
        await session.refresh(submission)
        return submission

    payload = dict(submission.metadata_payload or {})

    if submission.document_id is not None:
        document = await session.get(Document, submission.document_id)
        if document is not None and document.s3_key and not document.raw_purged_at:
            try:
                raw_pdf = await get_storage().load(document.s3_key)
                converted, compliant = convert_to_pdfa(raw_pdf)
                if compliant:
                    pdfa_key = f"cases/{case.id}/efiling/{submission.id}-pdfa.pdf"
                    await get_storage().save(pdfa_key, converted, "application/pdf")
                    payload["pdfa_document_key"] = pdfa_key
                submission.pdfa_compliant = compliant
            except Exception as exc:  # pragma: no cover - storage/tool dependent
                logger.warning(
                    "efiling_pdfa_conversion_skipped",
                    submission_id=str(submission.id),
                    error=str(exc),
                )

    submission.metadata_payload = payload
    submission.payload_hash = EFilingClient.hash_payload(payload)

    client = EFilingClient(
        provider=settings.efiling_provider,
        api_base=settings.efiling_api_base,
        api_key=settings.efiling_api_key,
    )
    result = await client.submit(payload)
    submission.tracking_number = result.get("tracking_number")
    submission.status = result.get("status", EFilingStatus.SUBMITTED.value)
    from datetime import UTC, datetime

    submission.submitted_at = datetime.now(UTC)

    await log_audit(
        session,
        user_id=user_id,
        action=AuditAction.EFILING_SUBMITTED,
        resource_type="efiling_submission",
        resource_id=submission.id,
        details={"tracking_number": submission.tracking_number},
    )
    await session.commit()
    await session.refresh(submission)
    return submission


async def get_efiling_status(
    session: AsyncSession,
    *,
    submission_id: uuid.UUID,
    user_id: uuid.UUID,
) -> EFilingSubmission:
    submission = await session.get(EFilingSubmission, submission_id)
    if submission is None:
        raise NotFoundError("Submission not found")
    case = await session.get(Case, submission.case_id)
    if case is None or case.user_id != user_id:
        raise NotFoundError("Submission not found")

    if submission.tracking_number:
        client = EFilingClient(
            provider=settings.efiling_provider,
            api_base=settings.efiling_api_base,
            api_key=settings.efiling_api_key,
        )
        result = await client.status(submission.tracking_number)
        new_status = result.get("status")
        if new_status and new_status != submission.status:
            submission.status = new_status
            await log_audit(
                session,
                user_id=user_id,
                action=AuditAction.EFILING_STATUS_UPDATED,
                resource_type="efiling_submission",
                resource_id=submission.id,
                details={"status": new_status},
            )
            await session.commit()
            await session.refresh(submission)
    return submission
