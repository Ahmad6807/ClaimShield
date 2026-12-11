"""V3 task polling for long-running maintenance jobs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.enums import AuditAction
from app.models.user import User
from app.schemas.common import TaskStatus
from app.utils.errors import NotFoundError

router = APIRouter(prefix="/tasks", tags=["v3-tasks"])

ANALYTICS_VIEW_TASK = "analytics-views-refresh"


@router.get("/{task_id}", response_model=TaskStatus)
async def get_task_status(
    task_id: str,
    _admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> TaskStatus:
    if task_id != ANALYTICS_VIEW_TASK:
        raise NotFoundError("Task not found")

    finished = (
        await session.execute(
            select(AuditLog)
            .where(
                AuditLog.action.in_(
                    [
                        AuditAction.ANALYTICS_VIEWS_REFRESHED.value,
                        AuditAction.ANALYTICS_REFRESH_COMPLETED.value,
                    ]
                )
            )
            .order_by(AuditLog.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if finished is None:
        return TaskStatus(task_id=task_id, status="PENDING")

    created_at = finished.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=UTC)
    if datetime.now(UTC) - created_at > timedelta(minutes=10):
        return TaskStatus(
            task_id=task_id,
            status="PENDING",
            result={"last_refresh": created_at.isoformat()},
        )
    return TaskStatus(
        task_id=task_id,
        status="COMPLETED",
        result={"last_refresh": created_at.isoformat()},
    )
