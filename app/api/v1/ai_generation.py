"""AI demand letter endpoints."""

from __future__ import annotations

import io
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip, get_current_user
from app.database import get_db
from app.models.enums import AuditAction
from app.models.user import User
from app.schemas.ai_generation import GenerateLetterRequest, GeneratedLetterRead
from app.schemas.common import TaskAccepted
from app.services import ai_service, case_service
from app.services.audit_service import record_audit
from app.services.pdf_service import build_demand_letter_pdf
from app.services.storage_service import get_storage
from app.tasks.dispatch import enqueue_letter_generation
from app.utils.errors import NotFoundError

router = APIRouter(prefix="/cases/{case_id}", tags=["ai-generation"])


@router.post(
    "/generate-letter",
    response_model=TaskAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def generate_letter(
    case_id: uuid.UUID,
    payload: GenerateLetterRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> TaskAccepted:
    case = await case_service.get_case_for_user(session, case_id, user)
    await ai_service.assert_generation_ready(session, case)

    version = await ai_service.next_letter_version(session, case.id)
    await record_audit(
        session,
        AuditAction.LETTER_GENERATION_STARTED,
        user_id=user.id,
        case_id=case.id,
        ip_address=client_ip(request),
        metadata={"version": version, "tone": payload.tone.value},
    )
    await session.commit()

    task_id = enqueue_letter_generation(case.id, payload.tone, version, background_tasks)
    return TaskAccepted(task_id=task_id, status="PENDING")


@router.get("/generated-letter", response_model=GeneratedLetterRead)
async def get_generated_letter(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> GeneratedLetterRead:
    await case_service.get_case_for_user(session, case_id, user)
    letter = await ai_service.latest_letter(session, case_id)
    if letter is None:
        raise NotFoundError("No demand letter has been generated for this case")

    response = GeneratedLetterRead.model_validate(letter)
    response.pdf_download_url = f"/api/v1/cases/{case_id}/generated-letter/pdf"
    return response


@router.get("/generated-letter/pdf")
async def download_generated_letter_pdf(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    case = await case_service.get_case_for_user(session, case_id, user)
    letter = await ai_service.latest_letter(session, case_id)
    if letter is None:
        raise NotFoundError("No demand letter has been generated for this case")

    storage = get_storage()
    data: bytes | None = None
    if letter.pdf_s3_key:
        try:
            data = await storage.load(letter.pdf_s3_key)
        except NotFoundError:
            data = None

    if data is None:
        # Self-heal a missing object by re-rendering from the stored text.
        data = build_demand_letter_pdf(case, letter.letter_text, letter.version)
        key = f"cases/{case_id}/letters/demand-v{letter.version}.pdf"
        url = await storage.save(key, data, "application/pdf")
        letter.pdf_s3_key = key
        letter.pdf_s3_url = url
        await session.commit()

    filename = f"demand-letter-case-{case_id}-v{letter.version}.pdf"
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(data)),
        },
    )
