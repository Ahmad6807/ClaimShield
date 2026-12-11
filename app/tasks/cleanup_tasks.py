"""Scheduled retention cleanup."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.audit_log import AuditLog
from app.models.case import Case
from app.models.court_form import GeneratedCourtForm
from app.models.document import Document
from app.models.enums import AuditAction
from app.models.generated_letter import GeneratedLetter
from app.models.mail import MailBatch
from app.models.response import CompanyResponse
from app.services.audit_service import record_audit
from app.services.storage_service import get_storage
from app.tasks.celery_app import celery_app
from app.tasks.session import run_task
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def purge_expired_data(session: AsyncSession) -> dict[str, int]:
    now = datetime.now(UTC)
    case_cutoff = now - timedelta(days=settings.soft_delete_retention_days)
    audit_cutoff = now - timedelta(days=settings.audit_retention_days)
    storage = get_storage()

    candidates = list(
        (
            await session.execute(
                select(Case).where(
                    Case.deleted_at.is_not(None), Case.deleted_at < case_cutoff
                )
            )
        )
        .scalars()
        .all()
    )

    # Legal records and paid mail must not disappear because a profile was
    # soft-deleted. Preserve the whole case while any V2 artifact exists.
    expired_cases: list[Case] = []
    held_case_ids: list[str] = []
    for case in candidates:
        has_mail = (
            await session.execute(
                select(MailBatch.id).where(MailBatch.case_id == case.id).limit(1)
            )
        ).scalar_one_or_none()
        has_court_form = (
            await session.execute(
                select(GeneratedCourtForm.id)
                .where(GeneratedCourtForm.case_id == case.id)
                .limit(1)
            )
        ).scalar_one_or_none()
        has_response = (
            await session.execute(
                select(CompanyResponse.id)
                .where(CompanyResponse.case_id == case.id)
                .limit(1)
            )
        ).scalar_one_or_none()
        if case.legal_hold or has_mail or has_court_form or has_response:
            held_case_ids.append(str(case.id))
            continue
        expired_cases.append(case)

    expired_case_ids = [case.id for case in expired_cases]

    documents_removed = 0
    if expired_case_ids:
        documents = list(
            (
                await session.execute(
                    select(Document).where(Document.case_id.in_(expired_case_ids))
                )
            )
            .scalars()
            .all()
        )
        for document in documents:
            try:
                await storage.delete(document.s3_key)
            except Exception:
                logger.warning(
                    "retention_storage_delete_failed", key=document.s3_key
                )
            documents_removed += 1

        # Remove generated artifacts whose rows cascade with the case.
        letters = list(
            (
                await session.execute(
                    select(GeneratedLetter).where(
                        GeneratedLetter.case_id.in_(expired_case_ids)
                    )
                )
            )
            .scalars()
            .all()
        )
        for letter in letters:
            if letter.pdf_s3_key:
                try:
                    await storage.delete(letter.pdf_s3_key)
                except Exception:
                    logger.warning(
                        "retention_storage_delete_failed", key=letter.pdf_s3_key
                    )

        # Cascades remove documents and letters via the FK configuration.
        for case in expired_cases:
            await session.delete(case)

    orphaned_documents = list(
        (
            await session.execute(
                select(Document).where(
                    Document.deleted_at.is_not(None), Document.deleted_at < case_cutoff
                )
            )
        )
        .scalars()
        .all()
    )
    for document in orphaned_documents:
        if document.case_id in expired_case_ids:
            continue
        try:
            await storage.delete(document.s3_key)
        except Exception:
            logger.warning("retention_storage_delete_failed", key=document.s3_key)
        await session.delete(document)
        documents_removed += 1

    audit_result = await session.execute(
        delete(AuditLog).where(AuditLog.created_at < audit_cutoff)
    )
    audits_removed = int(audit_result.rowcount or 0)

    if held_case_ids:
        await record_audit(
            session,
            AuditAction.DATA_RETENTION_HELD,
            metadata={
                "cases_held": len(held_case_ids),
                "case_ids": held_case_ids[:100],
                "reason": "legal hold, court form, mail, or company response",
            },
        )

    await record_audit(
        session,
        AuditAction.DATA_RETENTION_PURGE,
        metadata={
            "cases_removed": len(expired_case_ids),
            "documents_removed": documents_removed,
            "audit_logs_removed": audits_removed,
            "cases_held": len(held_case_ids),
            "case_cutoff": case_cutoff.isoformat(),
        },
    )
    await session.commit()
    return {
        "cases_removed": len(expired_case_ids),
        "documents_removed": documents_removed,
        "audit_logs_removed": audits_removed,
        "cases_held": len(held_case_ids),
    }


@celery_app.task(name="maintenance.cleanup")
def cleanup_task() -> dict[str, int]:
    async def work(session):
        return await purge_expired_data(session)

    return run_task(work)
