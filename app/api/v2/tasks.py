"""V2 task polling for court forms, mail, responses and analytics."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.config import settings
from app.database import get_db
from app.models.court_form import GeneratedCourtForm
from app.models.enums import (
    CourtFormGenerationStatus,
    MailStatus,
    ResponseStatus,
    UserRole,
)
from app.models.mail import MailBatch
from app.models.response import CompanyResponse
from app.models.user import User
from app.schemas.common import TaskStatus
from app.services import analytics_service, case_service
from app.utils.errors import ForbiddenError, NotFoundError

router = APIRouter(prefix="/tasks", tags=["v2-tasks"])


@router.get("/{task_id}", response_model=TaskStatus)
async def get_task_status(
    task_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> TaskStatus:
    if task_id.startswith("court-form-"):
        try:
            generated_id = uuid.UUID(task_id.removeprefix("court-form-"))
        except ValueError as exc:
            raise NotFoundError("Task not found") from exc
        row = await session.get(GeneratedCourtForm, generated_id)
        if row is None:
            raise NotFoundError("Task not found")
        await case_service.get_case_for_user(session, row.case_id, user)
        if row.status in {
            CourtFormGenerationStatus.READY.value,
            CourtFormGenerationStatus.NEEDS_REVIEW.value,
        }:
            return TaskStatus(
                task_id=task_id,
                status="COMPLETED",
                result={
                    "generated_court_form_id": str(row.id),
                    "warnings": row.warnings,
                },
            )
        if row.status == CourtFormGenerationStatus.FAILED.value:
            return TaskStatus(task_id=task_id, status="FAILED", error=row.error)
        return TaskStatus(
            task_id=task_id,
            status="PROCESSING",
            result={"generated_court_form_id": str(row.id)},
        )

    if task_id.startswith("mail-"):
        try:
            batch_id = uuid.UUID(task_id.removeprefix("mail-"))
        except ValueError as exc:
            raise NotFoundError("Task not found") from exc
        batch = await session.get(MailBatch, batch_id)
        if batch is None:
            raise NotFoundError("Task not found")
        await case_service.get_case_for_user(session, batch.case_id, user)
        if batch.status == MailStatus.FAILED.value:
            return TaskStatus(task_id=task_id, status="FAILED", error=batch.error)
        if batch.status in {
            MailStatus.SUBMITTED.value,
            MailStatus.IN_TRANSIT.value,
            MailStatus.DELIVERED.value,
            MailStatus.RETURNED.value,
        }:
            return TaskStatus(
                task_id=task_id,
                status="COMPLETED",
                result={
                    "batch_id": str(batch.id),
                    "mail_status": batch.status,
                    "tracking_number": batch.tracking_number,
                },
            )
        return TaskStatus(
            task_id=task_id,
            status="PROCESSING",
            result={"batch_id": str(batch.id)},
        )

    if task_id.startswith("response-"):
        try:
            response_id = uuid.UUID(task_id.removeprefix("response-"))
        except ValueError as exc:
            raise NotFoundError("Task not found") from exc
        response = await session.get(CompanyResponse, response_id)
        if response is None:
            raise NotFoundError("Task not found")
        await case_service.get_case_for_user(session, response.case_id, user)
        if response.status in {
            ResponseStatus.ANALYZED.value,
            ResponseStatus.NEEDS_REVIEW.value,
        }:
            return TaskStatus(
                task_id=task_id,
                status="COMPLETED",
                result={"company_response_id": str(response.id)},
            )
        if response.status == ResponseStatus.FAILED.value:
            return TaskStatus(task_id=task_id, status="FAILED", error=response.error)
        return TaskStatus(
            task_id=task_id,
            status="PROCESSING",
            result={"company_response_id": str(response.id)},
        )

    if task_id == "analytics-refresh":
        if user.role != UserRole.ADMIN.value:
            raise ForbiddenError("Administrator access required")
        run = await analytics_service.latest_refresh(session)
        if run is None:
            return TaskStatus(task_id=task_id, status="PENDING")
        if run.status == "FAILED":
            return TaskStatus(task_id=task_id, status="FAILED", error=run.error)
        if run.status == "COMPLETED":
            return TaskStatus(
                task_id=task_id,
                status="COMPLETED",
                result={"refresh_run_id": str(run.id), "rows": run.rows_processed},
            )
        return TaskStatus(task_id=task_id, status="PROCESSING")

    if settings.task_mode != "celery":
        raise NotFoundError("Task not found")

    from app.tasks.celery_app import celery_app

    async_result = celery_app.AsyncResult(task_id)
    if async_result.state == "SUCCESS":
        info = async_result.result
        return TaskStatus(
            task_id=task_id,
            status="COMPLETED",
            result=info if isinstance(info, dict) else {"result": info},
        )
    if async_result.state == "FAILURE":
        return TaskStatus(task_id=task_id, status="FAILED", error="Task failed")
    if async_result.state in {"STARTED", "RETRY"}:
        return TaskStatus(task_id=task_id, status="PROCESSING")
    return TaskStatus(task_id=task_id, status="PENDING")
