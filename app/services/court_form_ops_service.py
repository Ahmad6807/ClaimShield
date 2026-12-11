"""V3 court-form operations pipeline.

Legal/ops uploads an official PDF, the backend extracts its AcroForm fields,
an admin maps internal data to those fields, previews a filled sample, and
only then VERIFIES the version. The public API uses verified versions only.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.court_form import CourtFormTemplate, CourtFormVersion
from app.models.enums import AuditAction, CourtFormReviewStatus
from app.models.user import User
from app.services.audit_service import record_audit
from app.services.court_form_service import (
    build_field_values,
    validate_field_mapping,
)
from app.services.pdf_form_service import (
    add_disclaimer_page,
    fill_form,
    list_fields,
    sanitize_pdf,
)
from app.services.storage_service import get_storage
from app.utils.errors import ConflictError, NotFoundError, UnprocessableError
from app.utils.logger import get_logger

logger = get_logger(__name__)

PREVIEW_DISCLAIMER = (
    "PREVIEW ONLY - NOT A FILING\n\n"
    "This sample was filled with test data so an administrator can check the\n"
    "field mapping. Do not file this copy. Map every required field, then mark\n"
    "the template VERIFIED to make it available to the public API."
)

PREVIEW_SAMPLE_VALUES = {
    "case.id": "00000000-0000-0000-0000-000000000000",
    "case.item_description": "Sample refrigerator",
    "case.item_model": "SAMPLE-1000",
    "case.item_category": "Appliances",
    "case.company_name": "Sample Company Inc",
    "case.company_contact_email": "claims@sample.example",
    "case.claim_amount": "1899.00",
    "case.purchase_price": "1899.00",
    "case.purchase_date": "01/15/2026",
    "case.denial_reason": "Sample denial reason",
    "case.zip_code": "90001",
    "case.created_at": "01/20/2026",
    "user.full_name": "Sample Consumer",
    "user.email": "sample@example.com",
    "user.phone": "5555550100",
    "user.state_jurisdiction": "CA",
    "address.name": "Sample Consumer",
    "address.line1": "123 Sample Street",
    "address.line2": "Apt 4",
    "address.city": "Los Angeles",
    "address.state": "CA",
    "address.zip_code": "90001",
    "court.court_name": "Sample Superior Court",
    "court.county": "Sample County",
    "court.state": "CA",
    "today": "01/01/2026",
    "today_long": "January 01, 2026",
}


async def upload_draft_version(
    session: AsyncSession,
    *,
    admin: User,
    state: str,
    county: str | None,
    court_name: str,
    form_type: str,
    title: str,
    source_url: str | None,
    effective_date: date | None,
    data: bytes,
) -> tuple[CourtFormTemplate, CourtFormVersion, dict[str, dict[str, Any]]]:
    """Store a raw official PDF and return its extracted AcroForm fields."""

    if not data.startswith(b"%PDF-"):
        raise UnprocessableError("Court-form template must be a PDF")
    if len(data) > settings.max_upload_size_mb * 1024 * 1024:
        raise UnprocessableError("Court form exceeds the upload size limit")

    sanitized, page_count = sanitize_pdf(data)
    if page_count > settings.court_form_max_pages:
        raise UnprocessableError("Court form exceeds the configured page limit")
    fields = list_fields(sanitized)
    if not fields:
        raise UnprocessableError(
            "The PDF has no AcroForm fields. Scanned or XFA forms require manual review."
        )

    state = state.strip().upper()
    template = (
        await session.execute(
            select(CourtFormTemplate).where(
                CourtFormTemplate.state == state,
                CourtFormTemplate.county == county,
                CourtFormTemplate.court_name == court_name,
                CourtFormTemplate.form_type == form_type,
            )
        )
    ).scalar_one_or_none()
    if template is None:
        template = CourtFormTemplate(
            state=state,
            county=county,
            court_name=court_name,
            form_type=form_type,
            title=title,
            source_url=source_url,
            is_active=True,
        )
        session.add(template)
        await session.flush()
    else:
        template.title = title
        template.source_url = source_url

    next_version = (
        await session.execute(
            select(func.max(CourtFormVersion.version)).where(
                CourtFormVersion.court_form_id == template.id
            )
        )
    ).scalar_one() or 0
    version_number = int(next_version) + 1
    key = f"court-forms/{template.id}/v{version_number}.pdf"
    url = await get_storage().save(key, sanitized, "application/pdf")

    version = CourtFormVersion(
        court_form_id=template.id,
        version=version_number,
        s3_url=url,
        s3_key=key,
        sha256=hashlib.sha256(sanitized).hexdigest(),
        page_count=page_count,
        field_mapping={},
        field_schema={
            "pdf_fields": fields,
            "extracted_at": None,
            "page_count": page_count,
        },
        effective_date=effective_date,
        review_status=CourtFormReviewStatus.DRAFT.value,
    )
    session.add(version)
    await session.flush()
    await record_audit(
        session,
        AuditAction.COURT_FORM_VERSION_UPLOADED,
        user_id=admin.id,
        metadata={
            "court_form_id": str(template.id),
            "version_id": str(version.id),
            "version": version.version,
            "field_count": len(fields),
            "sha256": version.sha256,
        },
    )
    return template, version, fields


async def resolve_version(
    session: AsyncSession,
    form_id: uuid.UUID,
    version_id: uuid.UUID | None = None,
) -> CourtFormVersion:
    query = select(CourtFormVersion).where(CourtFormVersion.court_form_id == form_id)
    if version_id is not None:
        query = query.where(CourtFormVersion.id == version_id)
    else:
        query = query.where(
            CourtFormVersion.review_status == CourtFormReviewStatus.DRAFT.value
        )
    version = (
        await session.execute(query.order_by(CourtFormVersion.version.desc()).limit(1))
    ).scalar_one_or_none()
    if version is None:
        raise NotFoundError("Court form version not found")
    return version


def _fields_for(version: CourtFormVersion) -> dict[str, dict[str, Any]]:
    schema = version.field_schema or {}
    fields = schema.get("pdf_fields")
    if isinstance(fields, dict) and fields:
        return fields
    raise ConflictError(
        "This version has no extracted fields; upload the PDF again to re-extract"
    )


async def get_fields(
    session: AsyncSession, form_id: uuid.UUID, version_id: uuid.UUID | None
) -> dict[str, Any]:
    version = await resolve_version(session, form_id, version_id)
    return {
        "court_form_id": str(form_id),
        "version_id": str(version.id),
        "version": version.version,
        "review_status": version.review_status,
        "fields": _fields_for(version),
        "mapping": version.field_mapping or {},
    }


async def save_mapping(
    session: AsyncSession,
    form_id: uuid.UUID,
    *,
    admin: User,
    mapping: dict[str, Any],
    version_id: uuid.UUID | None = None,
) -> CourtFormVersion:
    version = await resolve_version(session, form_id, version_id)
    if version.review_status == CourtFormReviewStatus.RETIRED.value:
        raise ConflictError("Retired versions cannot be remapped")
    fields = _fields_for(version)
    validate_field_mapping(mapping, fields)
    version.field_mapping = mapping
    await session.flush()
    await record_audit(
        session,
        AuditAction.COURT_FORM_MAPPING_UPDATED,
        user_id=admin.id,
        metadata={
            "court_form_id": str(form_id),
            "version_id": str(version.id),
            "mapped_fields": len(mapping),
        },
    )
    return version


async def render_preview(
    session: AsyncSession,
    form_id: uuid.UUID,
    *,
    admin: User,
    version_id: uuid.UUID | None = None,
) -> bytes:
    """Fill the template with sample data so an admin can check the mapping."""

    version = await resolve_version(session, form_id, version_id)
    template = await session.get(CourtFormTemplate, form_id)
    if template is None:
        raise NotFoundError("Court form not found")
    mapping = version.field_mapping or {}
    if not mapping:
        raise ConflictError("Save a field mapping before previewing")
    fields = _fields_for(version)
    validate_field_mapping(mapping, fields)

    template_bytes = await get_storage().load(version.s3_key)
    available = list_fields(template_bytes)
    values: dict[str, str] = {}
    for pdf_field, rule in mapping.items():
        if pdf_field not in available:
            continue
        sample = PREVIEW_SAMPLE_VALUES.get(str(rule.get("source")), "SAMPLE")
        if rule.get("source") == "literal":
            sample = str(rule.get("literal") or "SAMPLE")
        values[pdf_field] = sample
    filled = fill_form(template_bytes, values)
    preview = add_disclaimer_page(
        filled,
        title=f"PREVIEW - {template.title}",
        disclaimer=PREVIEW_DISCLAIMER,
        source_note=f"Template version {version.version} - {len(values)} fields filled",
    )
    await record_audit(
        session,
        AuditAction.COURT_FORM_PREVIEWED,
        user_id=admin.id,
        metadata={
            "court_form_id": str(form_id),
            "version_id": str(version.id),
            "filled_fields": len(values),
        },
    )
    return preview


async def verify_version(
    session: AsyncSession,
    form_id: uuid.UUID,
    *,
    admin: User,
    version_id: uuid.UUID | None = None,
) -> CourtFormVersion:
    version = await resolve_version(session, form_id, version_id)
    if version.review_status == CourtFormReviewStatus.VERIFIED.value:
        return version
    fields = _fields_for(version)
    mapping = version.field_mapping or {}
    if not mapping:
        raise ConflictError("Map at least one field before verifying the form")
    validate_field_mapping(mapping, fields)

    version.review_status = CourtFormReviewStatus.VERIFIED.value
    version.approved_by = admin.id
    await session.flush()
    await record_audit(
        session,
        AuditAction.COURT_FORM_VERIFIED,
        user_id=admin.id,
        metadata={
            "court_form_id": str(form_id),
            "version_id": str(version.id),
            "version": version.version,
            "mapped_fields": len(mapping),
        },
    )
    return version


async def list_versions(
    session: AsyncSession, form_id: uuid.UUID
) -> list[CourtFormVersion]:
    return list(
        (
            await session.execute(
                select(CourtFormVersion)
                .where(CourtFormVersion.court_form_id == form_id)
                .order_by(CourtFormVersion.version.desc())
            )
        )
        .scalars()
        .all()
    )


async def preview_case_values(
    session: AsyncSession,
    form_id: uuid.UUID,
    *,
    case: Any,
    user: User,
    version_id: uuid.UUID | None = None,
) -> tuple[dict[str, str], list[str]]:
    """Map a real case through the saved mapping (no PDF render).

    Used by ops to confirm a verified template maps real data correctly.
    """

    version = await resolve_version(session, form_id, version_id)
    template = await session.get(CourtFormTemplate, form_id)
    if template is None:
        raise NotFoundError("Court form not found")
    from app.services.court_form_service import _default_address

    address = await _default_address(session, user.id)
    return build_field_values(
        version.field_mapping or {},
        case=case,
        user=user,
        address=address,
        court_form=template,
        available_fields=_fields_for(version),
        field_schema=version.field_schema,
    )
