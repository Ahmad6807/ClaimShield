"""V2 court-form eligibility, generation and admin template endpoints."""

from __future__ import annotations

import io
import json
import uuid
from datetime import date

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip, get_current_user, require_admin
from app.config import settings
from app.database import get_db
from app.models.court_form import CourtFormTemplate, CourtFormVersion
from app.models.enums import AuditAction, CourtFormGenerationStatus
from app.models.user import User
from app.schemas.common import TaskAccepted
from app.schemas.court_form import (
    CourtFormSummary,
    EligibleCourt,
    GenerateCourtFormsRequest,
    GeneratedCourtFormRead,
)
from app.services import case_service, court_form_service
from app.services.audit_service import record_audit
from app.services.storage_service import get_storage
from app.tasks.dispatch import enqueue_court_form_generation
from app.utils.errors import ConflictError, PayloadTooLargeError, UnprocessableError

router = APIRouter(tags=["v2-court-forms"])


@router.get(
    "/cases/{case_id}/eligible-courts",
    response_model=list[EligibleCourt],
)
async def eligible_courts(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[EligibleCourt]:
    case = await case_service.get_case_for_user(session, case_id, user)
    groups = await court_form_service.eligible_courts(session, case, user)
    return [
        EligibleCourt(
            court_name=group["court_name"],
            state=group["state"],
            county=group["county"],
            max_claim_amount=group["max_claim_amount"],
            required_form_types=group["required_form_types"],
            forms=[CourtFormSummary.model_validate(form) for form in group["forms"]],
            notes=group["notes"],
        )
        for group in groups
    ]


@router.post(
    "/cases/{case_id}/generate-court-forms",
    response_model=list[TaskAccepted],
    status_code=status.HTTP_202_ACCEPTED,
)
async def generate_court_forms(
    case_id: uuid.UUID,
    payload: GenerateCourtFormsRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[TaskAccepted]:
    case = await case_service.get_case_for_user(session, case_id, user)
    generated = await court_form_service.request_generation(
        session,
        case,
        user,
        payload.court_form_ids,
        ip_address=client_ip(request),
    )
    await session.commit()
    accepted = []
    for item in generated:
        task_id = enqueue_court_form_generation(item.id, background_tasks)
        accepted.append(TaskAccepted(task_id=task_id, status="PENDING"))
    return accepted


@router.get(
    "/cases/{case_id}/court-forms",
    response_model=list[GeneratedCourtFormRead],
)
async def list_court_forms(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[GeneratedCourtFormRead]:
    await case_service.get_case_for_user(session, case_id, user)
    rows = await court_form_service.list_generated(session, case_id)
    result = []
    for row in rows:
        read = GeneratedCourtFormRead.model_validate(row)
        if row.s3_key:
            read.download_url = f"/api/v2/cases/{case_id}/court-forms/{row.id}/download"
        result.append(read)
    return result


@router.get("/cases/{case_id}/court-forms/{form_id}/download")
async def download_court_form(
    case_id: uuid.UUID,
    form_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    generated, _case = await court_form_service.get_generated_for_user(
        session, case_id, form_id, user
    )
    if not generated.s3_key:
        raise ConflictError("This court form has not finished generating")
    if generated.status not in {
        CourtFormGenerationStatus.READY.value,
        CourtFormGenerationStatus.NEEDS_REVIEW.value,
    }:
        raise ConflictError("This court form is not available for download")
    data = await get_storage().load(generated.s3_key)
    await record_audit(
        session,
        AuditAction.COURT_FORM_DOWNLOADED,
        user_id=user.id,
        case_id=case_id,
        ip_address=client_ip(request),
        metadata={"generated_court_form_id": str(generated.id)},
    )
    await session.commit()
    filename = f"court-form-{generated.id}.pdf"
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(data)),
        },
    )


async def _read_upload(file: UploadFile) -> bytes:
    limit = settings.max_upload_size_mb * 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise PayloadTooLargeError(
                f"File exceeds the {settings.max_upload_size_mb} MB upload limit"
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post(
    "/admin/court-forms",
    status_code=status.HTTP_201_CREATED,
)
async def create_court_form_template(
    request: Request,
    state: str = Form(..., min_length=2, max_length=2),
    county: str | None = Form(default=None, max_length=100),
    court_name: str = Form(..., min_length=1, max_length=255),
    form_type: str = Form(..., min_length=1, max_length=50),
    title: str = Form(..., min_length=1, max_length=255),
    source_url: str | None = Form(default=None),
    effective_date: str | None = Form(default=None),
    mapping: str = Form(...),
    field_schema: str | None = Form(default=None),
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> dict:
    try:
        mapping_data = json.loads(mapping)
        schema_data = json.loads(field_schema) if field_schema else None
    except json.JSONDecodeError as exc:
        raise UnprocessableError("mapping and field_schema must be valid JSON") from exc
    parsed_date = None
    if effective_date:
        try:
            parsed_date = date.fromisoformat(effective_date)
        except ValueError as exc:
            raise UnprocessableError("effective_date must be YYYY-MM-DD") from exc
    data = await _read_upload(file)
    if not data.startswith(b"%PDF-"):
        raise UnprocessableError("Court-form template must be a PDF")

    template, version = await court_form_service.create_template(
        session,
        state=state,
        county=county,
        court_name=court_name,
        form_type=form_type,
        title=title,
        source_url=source_url,
        field_mapping=mapping_data,
        field_schema=schema_data,
        effective_date=parsed_date,
        data=data,
        admin=admin,
    )
    await session.commit()
    return {
        "court_form_id": str(template.id),
        "version_id": str(version.id),
        "version": version.version,
        "page_count": version.page_count,
        "review_status": version.review_status,
    }


@router.get("/admin/court-forms")
async def list_court_form_templates(
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    del admin
    templates = list(
        (await session.execute(select(CourtFormTemplate).order_by(CourtFormTemplate.created_at.desc())))
        .scalars()
        .all()
    )
    result = []
    for template in templates:
        versions = list(
            (
                await session.execute(
                    select(CourtFormVersion)
                    .where(CourtFormVersion.court_form_id == template.id)
                    .order_by(CourtFormVersion.version.desc())
                )
            )
            .scalars()
            .all()
        )
        result.append(
            {
                "id": str(template.id),
                "state": template.state,
                "county": template.county,
                "court_name": template.court_name,
                "form_type": template.form_type,
                "title": template.title,
                "is_active": template.is_active,
                "versions": [
                    {
                        "id": str(version.id),
                        "version": version.version,
                        "review_status": version.review_status,
                        "page_count": version.page_count,
                    }
                    for version in versions
                ],
            }
        )
    return result


@router.post("/admin/court-forms/versions/{version_id}/approve")
async def approve_court_form_version(
    version_id: uuid.UUID,
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> dict:
    version = await court_form_service.approve_version(session, version_id, admin)
    await session.commit()
    return {"version_id": str(version.id), "review_status": version.review_status}
