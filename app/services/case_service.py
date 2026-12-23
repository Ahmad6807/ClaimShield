"""Case lifecycle, ownership and state-machine rules."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.case import Case
from app.models.document import Document
from app.models.enums import AuditAction, CaseStatus, UserRole
from app.models.generated_letter import GeneratedLetter
from app.models.user import User
from app.schemas.case import CaseCreate, CaseUpdate
from app.services.audit_service import record_audit
from app.utils.errors import ConflictError, NotFoundError

# Authoritative transition map. Document processing drives
# DRAFT -> PROCESSING_DOCS -> READY_FOR_REVIEW; the remaining states are
# advanced by the user or by integrations.
ALLOWED_TRANSITIONS: dict[CaseStatus, set[CaseStatus]] = {
    CaseStatus.DRAFT: {CaseStatus.PROCESSING_DOCS, CaseStatus.CLOSED},
    CaseStatus.PROCESSING_DOCS: {
        CaseStatus.READY_FOR_REVIEW,
        CaseStatus.DRAFT,
        CaseStatus.CLOSED,
    },
    CaseStatus.READY_FOR_REVIEW: {
        CaseStatus.SIGNED,
        CaseStatus.PROCESSING_DOCS,
        CaseStatus.CLOSED,
    },
    CaseStatus.SIGNED: {CaseStatus.SENT, CaseStatus.CLOSED},
    CaseStatus.SENT: {
        CaseStatus.AWAITING_RESPONSE,
        CaseStatus.ESCALATED,
        CaseStatus.RESPONSE_RECEIVED,
        CaseStatus.CLOSED,
    },
    CaseStatus.AWAITING_RESPONSE: {
        CaseStatus.ESCALATED,
        CaseStatus.RESPONSE_RECEIVED,
        CaseStatus.CLOSED,
    },
    CaseStatus.ESCALATED: {
        CaseStatus.AWAITING_RESPONSE,
        CaseStatus.RESPONSE_RECEIVED,
        CaseStatus.CLOSED,
    },
    CaseStatus.RESPONSE_RECEIVED: {
        CaseStatus.ESCALATED,
        CaseStatus.AWAITING_RESPONSE,
        CaseStatus.SETTLED,
        CaseStatus.CLOSED,
    },
    CaseStatus.SETTLED: {CaseStatus.CLOSED},
    CaseStatus.CLOSED: set(),
}

# Transitions a client may request directly. Processing transitions are owned
# by the worker so a case cannot claim READY_FOR_REVIEW with broken documents.
USER_ALLOWED_TARGETS: dict[CaseStatus, set[CaseStatus]] = {
    CaseStatus.DRAFT: {CaseStatus.CLOSED},
    CaseStatus.PROCESSING_DOCS: {CaseStatus.CLOSED},
    CaseStatus.READY_FOR_REVIEW: {CaseStatus.SIGNED, CaseStatus.CLOSED},
    CaseStatus.SIGNED: {CaseStatus.SENT, CaseStatus.CLOSED},
    CaseStatus.SENT: {
        CaseStatus.AWAITING_RESPONSE,
        CaseStatus.ESCALATED,
        CaseStatus.RESPONSE_RECEIVED,
        CaseStatus.CLOSED,
    },
    CaseStatus.AWAITING_RESPONSE: {
        CaseStatus.ESCALATED,
        CaseStatus.RESPONSE_RECEIVED,
        CaseStatus.CLOSED,
    },
    CaseStatus.ESCALATED: {
        CaseStatus.AWAITING_RESPONSE,
        CaseStatus.RESPONSE_RECEIVED,
        CaseStatus.CLOSED,
    },
    CaseStatus.RESPONSE_RECEIVED: {
        CaseStatus.ESCALATED,
        CaseStatus.AWAITING_RESPONSE,
        CaseStatus.SETTLED,
        CaseStatus.CLOSED,
    },
    CaseStatus.SETTLED: {CaseStatus.CLOSED},
    CaseStatus.CLOSED: set(),
}

LOCKED_STATUSES = {
    CaseStatus.SIGNED,
    CaseStatus.SENT,
    CaseStatus.AWAITING_RESPONSE,
    CaseStatus.ESCALATED,
    CaseStatus.RESPONSE_RECEIVED,
    CaseStatus.SETTLED,
    CaseStatus.CLOSED,
}


async def get_case_for_user(
    session: AsyncSession,
    case_id: uuid.UUID,
    user: User,
    *,
    include_deleted: bool = False,
) -> Case:
    query = select(Case).where(Case.id == case_id)
    if not include_deleted:
        query = query.where(Case.deleted_at.is_(None))
    case = (await session.execute(query)).scalar_one_or_none()
    if case is None:
        raise NotFoundError("Case not found")
    if case.user_id != user.id and user.role != UserRole.ADMIN.value:
        # Return 404 rather than 403 to avoid leaking case existence.
        raise NotFoundError("Case not found")
    return case


async def list_cases(
    session: AsyncSession,
    user: User,
    *,
    page: int,
    per_page: int,
    status: CaseStatus | None = None,
) -> tuple[list[Case], int]:
    conditions = [Case.deleted_at.is_(None)]
    if user.role != UserRole.ADMIN.value:
        conditions.append(Case.user_id == user.id)
    if status is not None:
        conditions.append(Case.status == status.value)

    total = (
        await session.execute(select(func.count()).select_from(Case).where(*conditions))
    ).scalar_one()
    result = await session.execute(
        select(Case)
        .where(*conditions)
        .order_by(Case.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    return list(result.scalars().all()), int(total)


async def create_case(
    session: AsyncSession,
    user: User,
    payload: CaseCreate,
    *,
    ip_address: str | None = None,
) -> Case:
    case = Case(
        user_id=user.id,
        status=CaseStatus.DRAFT.value,
        **payload.model_dump(),
    )
    session.add(case)
    await session.flush()
    await record_audit(
        session,
        AuditAction.CASE_CREATED,
        user_id=user.id,
        case_id=case.id,
        ip_address=ip_address,
        metadata={"company_name": case.company_name},
    )
    return case


def ensure_case_editable(case: Case) -> None:
    if CaseStatus(case.status) in LOCKED_STATUSES:
        raise ConflictError(
            "This case is locked after signing and can no longer be edited"
        )


async def update_case(
    session: AsyncSession,
    case: Case,
    payload: CaseUpdate,
    *,
    actor: User,
    ip_address: str | None = None,
) -> Case:
    ensure_case_editable(case)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        return case
    allowed = set(CaseUpdate.model_fields)
    for field, value in changes.items():
        if field not in allowed:
            continue
        setattr(case, field, value)
    await session.flush()
    await record_audit(
        session,
        AuditAction.CASE_UPDATED,
        user_id=actor.id,
        case_id=case.id,
        ip_address=ip_address,
        metadata={"fields": sorted(changes.keys())},
    )
    return case


async def soft_delete_case(
    session: AsyncSession,
    case: Case,
    *,
    actor: User,
    ip_address: str | None = None,
) -> None:
    if CaseStatus(case.status) not in {CaseStatus.DRAFT, CaseStatus.READY_FOR_REVIEW}:
        raise ConflictError(
            "Only draft or ready-for-review cases can be deleted"
        )
    case.deleted_at = datetime.now(UTC)
    await session.flush()
    await record_audit(
        session,
        AuditAction.CASE_DELETED,
        user_id=actor.id,
        case_id=case.id,
        ip_address=ip_address,
    )


async def _assert_documents_ready(session: AsyncSession, case: Case) -> None:
    unprocessed = (
        await session.execute(
            select(func.count())
            .select_from(Document)
            .where(
                Document.case_id == case.id,
                Document.deleted_at.is_(None),
                Document.is_processed.is_(False),
                # Terminal OCR failures are surfaced on the document itself;
                # they must not lock a case once usable documents exist.
                Document.processing_error.is_(None),
            )
        )
    ).scalar_one()
    if unprocessed:
        raise ConflictError(
            "All documents must finish processing before this transition",
            details={"unprocessed_documents": int(unprocessed)},
        )


async def transition_case(
    session: AsyncSession,
    case: Case,
    target: CaseStatus,
    *,
    actor_id: uuid.UUID | None,
    ip_address: str | None = None,
    note: str | None = None,
    enforce_user_rules: bool = True,
) -> Case:
    current = CaseStatus(case.status)
    if target == current:
        raise ConflictError(f"Case is already {target.value}")

    allowed = ALLOWED_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise ConflictError(
            f"Cannot transition from {current.value} to {target.value}",
            details={"allowed": sorted(status.value for status in allowed)},
        )

    if enforce_user_rules and target not in USER_ALLOWED_TARGETS.get(current, set()):
        raise ConflictError(
            "This transition is managed by document processing or integrations"
        )

    if target == CaseStatus.READY_FOR_REVIEW:
        await _assert_documents_ready(session, case)
        has_documents = (
            await session.execute(
                select(func.count())
                .select_from(Document)
                .where(
                    Document.case_id == case.id,
                    Document.deleted_at.is_(None),
                    Document.is_processed.is_(True),
                )
            )
        ).scalar_one()
        if not has_documents:
            raise ConflictError("At least one processed document is required")

    if target == CaseStatus.SIGNED:
        await _assert_documents_ready(session, case)
        has_letter = (
            await session.execute(
                select(func.count())
                .select_from(GeneratedLetter)
                .where(GeneratedLetter.case_id == case.id)
            )
        ).scalar_one()
        if not has_letter:
            raise ConflictError(
                "Generate the demand letter before marking the case as signed"
            )

    previous = current
    case.status = target.value
    await session.flush()
    await record_audit(
        session,
        AuditAction.CASE_STATUS_CHANGED,
        user_id=actor_id,
        case_id=case.id,
        ip_address=ip_address,
        metadata={
            "from": previous.value,
            "to": target.value,
            "note": note,
        },
    )
    return case
