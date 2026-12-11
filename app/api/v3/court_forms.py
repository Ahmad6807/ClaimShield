"""V3 admin court-form operations: upload, map, preview, verify."""

from __future__ import annotations

import io
import uuid
from datetime import date

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip, require_admin
from app.api.v2.court_forms import _read_upload
from app.database import get_db
from app.models.court_form import CourtFormTemplate
from app.models.enums import AuditAction
from app.models.user import User
from app.schemas.court_form_ops import (
    CourtFormFieldsRead,
    CourtFormUploadRead,
    CourtFormVersionStateRead,
    FieldMappingUpdate,
    VersionVerification,
)
from app.services import court_form_ops_service
from app.services.audit_service import record_audit
from app.utils.errors import UnprocessableError

router = APIRouter(prefix="/admin/court-forms", tags=["v3-court-forms"])


@router.post(
    "/upload",
    response_model=CourtFormUploadRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_court_form(
    request: Request,
    state: str = Form(..., min_length=2, max_length=2),
    court_name: str = Form(..., min_length=1, max_length=255),
    form_type: str = Form(..., min_length=1, max_length=50),
    title: str = Form(..., min_length=1, max_length=255),
    county: str | None = Form(default=None, max_length=100),
    source_url: str | None = Form(default=None),
    effective_date: str | None = Form(default=None),
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> CourtFormUploadRead:
    parsed_date = None
    if effective_date:
        try:
            parsed_date = date.fromisoformat(effective_date)
        except ValueError as exc:
            raise UnprocessableError("effective_date must be YYYY-MM-DD") from exc
    data = await _read_upload(file)

    template, version, fields = await court_form_ops_service.upload_draft_version(
        session,
        admin=admin,
        state=state,
        county=county,
        court_name=court_name,
        form_type=form_type,
        title=title,
        source_url=source_url,
        effective_date=parsed_date,
        data=data,
    )
    await record_audit(
        session,
        AuditAction.COURT_FORM_TEMPLATE_CREATED,
        user_id=admin.id,
        ip_address=client_ip(request),
        metadata={
            "court_form_id": str(template.id),
            "version_id": str(version.id),
            "source_url": source_url,
        },
    )
    await session.commit()
    return CourtFormUploadRead(
        court_form_id=template.id,
        version_id=version.id,
        version=version.version,
        page_count=version.page_count,
        review_status=version.review_status,
        field_count=len(fields),
        fields=fields,
    )


@router.get("/{form_id}/fields", response_model=CourtFormFieldsRead)
async def get_fields(
    form_id: uuid.UUID,
    version_id: uuid.UUID | None = None,
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> CourtFormFieldsRead:
    del admin
    result = await court_form_ops_service.get_fields(session, form_id, version_id)
    return CourtFormFieldsRead(**result)


@router.get("/{form_id}/versions", response_model=list[CourtFormVersionStateRead])
async def list_versions(
    form_id: uuid.UUID,
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> list[CourtFormVersionStateRead]:
    del admin
    versions = await court_form_ops_service.list_versions(session, form_id)
    return [
        CourtFormVersionStateRead(
            court_form_id=form_id,
            version_id=version.id,
            version=version.version,
            review_status=version.review_status,
            mapped_fields=len(version.field_mapping or {}),
            effective_date=version.effective_date,
        )
        for version in versions
    ]


@router.put("/{form_id}/mapping", response_model=CourtFormVersionStateRead)
async def update_mapping(
    form_id: uuid.UUID,
    payload: FieldMappingUpdate,
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> CourtFormVersionStateRead:
    version = await court_form_ops_service.save_mapping(
        session,
        form_id,
        admin=admin,
        mapping=payload.mapping,
        version_id=payload.version_id,
    )
    await session.commit()
    return CourtFormVersionStateRead(
        court_form_id=form_id,
        version_id=version.id,
        version=version.version,
        review_status=version.review_status,
        mapped_fields=len(version.field_mapping or {}),
        effective_date=version.effective_date,
    )


@router.get("/{form_id}/preview")
async def preview_court_form(
    form_id: uuid.UUID,
    request: Request,
    version_id: uuid.UUID | None = None,
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    del request
    pdf = await court_form_ops_service.render_preview(
        session, form_id, admin=admin, version_id=version_id
    )
    await session.commit()
    filename = f"court-form-preview-{form_id}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Content-Length": str(len(pdf)),
        },
    )


@router.post("/{form_id}/verify", response_model=CourtFormVersionStateRead)
async def verify_court_form(
    form_id: uuid.UUID,
    request: Request,
    payload: VersionVerification | None = None,
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> CourtFormVersionStateRead:
    version = await court_form_ops_service.verify_version(
        session,
        form_id,
        admin=admin,
        version_id=payload.version_id if payload else None,
    )
    await record_audit(
        session,
        AuditAction.COURT_FORM_VERIFIED,
        user_id=admin.id,
        ip_address=client_ip(request),
        metadata={
            "court_form_id": str(form_id),
            "version_id": str(version.id),
            "version": version.version,
        },
    )
    await session.commit()
    return CourtFormVersionStateRead(
        court_form_id=form_id,
        version_id=version.id,
        version=version.version,
        review_status=version.review_status,
        mapped_fields=len(version.field_mapping or {}),
        effective_date=version.effective_date,
    )


@router.get("", response_model=list[dict])
async def list_templates(
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Compact registry view for the ops console."""

    del admin
    from sqlalchemy import select

    rows = list(
        (await session.execute(select(CourtFormTemplate).order_by(CourtFormTemplate.created_at.desc())))
        .scalars()
        .all()
    )
    return [
        {
            "id": str(row.id),
            "state": row.state,
            "county": row.county,
            "court_name": row.court_name,
            "form_type": row.form_type,
            "title": row.title,
            "is_active": row.is_active,
        }
        for row in rows
    ]
