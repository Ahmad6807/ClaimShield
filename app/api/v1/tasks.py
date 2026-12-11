"""Async task status polling."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.config import settings
from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.document import Document
from app.models.generated_letter import GeneratedLetter
from app.models.user import User
from app.schemas.common import TaskStatus
from app.services import case_service
from app.utils.errors import NotFoundError, ServiceUnavailableError

router = APIRouter(prefix="/tasks", tags=["tasks"])


async def _document_task_status(
    session: AsyncSession, task_id: str, user: User
) -> TaskStatus:
    try:
        document_id = uuid.UUID(task_id.removeprefix("doc-"))
    except ValueError as exc:
        raise NotFoundError("Task not found") from exc
    document = await session.get(Document, document_id)
    if document is None:
        raise NotFoundError("Task not found")
    await case_service.get_case_for_user(session, document.case_id, user)

    if document.is_processed:
        return TaskStatus(
            task_id=task_id,
            status="COMPLETED",
            result={"document_id": str(document.id), "is_processed": True},
        )
    if document.processing_error:
        return TaskStatus(
            task_id=task_id,
            status="FAILED",
            result={"document_id": str(document.id)},
            error=document.processing_error,
        )
    return TaskStatus(
        task_id=task_id,
        status="PENDING",
        result={"document_id": str(document.id)},
    )


async def _letter_task_status(
    session: AsyncSession, task_id: str, user: User
) -> TaskStatus:
    raw = task_id.removeprefix("letter-")
    try:
        case_part, version_part = raw.rsplit("-", 1)
        case_id = uuid.UUID(case_part)
        version = int(version_part)
    except (ValueError, AttributeError) as exc:
        raise NotFoundError("Task not found") from exc

    await case_service.get_case_for_user(session, case_id, user)
    letter = (
        await session.execute(
            select(GeneratedLetter).where(
                GeneratedLetter.case_id == case_id,
                GeneratedLetter.version == version,
            )
        )
    ).scalar_one_or_none()
    if letter is not None:
        return TaskStatus(
            task_id=task_id,
            status="COMPLETED",
            result={"letter_id": str(letter.id), "version": letter.version},
        )

    failures = (
        await session.execute(
            select(AuditLog)
            .where(
                AuditLog.case_id == case_id,
                AuditLog.action == "LETTER_GENERATION_FAILED",
            )
            .order_by(AuditLog.created_at.desc())
            .limit(20)
        )
    ).scalars().all()
    if any((log.details or {}).get("version") == version for log in failures):
        return TaskStatus(
            task_id=task_id,
            status="FAILED",
            error="Letter generation failed. Please retry or contact support.",
        )
    return TaskStatus(task_id=task_id, status="PROCESSING")


@router.get("/{task_id}", response_model=TaskStatus)
async def get_task_status(
    task_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> TaskStatus:
    if task_id.startswith("doc-"):
        return await _document_task_status(session, task_id, user)
    if task_id.startswith("letter-"):
        return await _letter_task_status(session, task_id, user)

    if settings.task_mode != "celery":
        raise NotFoundError("Task not found")

    from app.tasks.celery_app import celery_app

    try:
        async_result = celery_app.AsyncResult(task_id)
        state = async_result.state
        info = async_result.result if state in {"SUCCESS", "FAILURE"} else None
    except Exception as exc:
        raise ServiceUnavailableError("Task status is temporarily unavailable") from exc

    if state == "SUCCESS":
        result = info if isinstance(info, dict) else {"result": info}
        return TaskStatus(task_id=task_id, status="COMPLETED", result=result)
    if state == "FAILURE":
        return TaskStatus(
            task_id=task_id,
            status="FAILED",
            error="Task failed. Please contact support with the task id.",
        )
    if state in {"STARTED", "RETRY"}:
        return TaskStatus(task_id=task_id, status="PROCESSING")
    return TaskStatus(task_id=task_id, status="PENDING")
