"""V2 aggregate analytics and class-action candidate endpoints."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.database import get_db
from app.models.user import User
from app.schemas.analytics import AnalyticsRefreshRead, BadActorRead, DenialPatternRead
from app.schemas.common import TaskAccepted
from app.services import analytics_service
from app.tasks.dispatch import enqueue_analytics_refresh

router = APIRouter(tags=["v2-analytics"])


def require_admin_or_user(user: User = Depends(get_current_user)) -> User:
    """Analytics reads are authenticated; mutations remain admin-only."""

    return user


@router.get("/analytics/bad-actors", response_model=list[BadActorRead])
async def bad_actors(
    state: str | None = Query(default=None, min_length=2, max_length=2),
    category: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    _user: User = Depends(require_admin_or_user),
    session: AsyncSession = Depends(get_db),
):
    return await analytics_service.bad_actors(
        session, state=state, category=category, limit=limit
    )


@router.get("/analytics/patterns", response_model=list[DenialPatternRead])
async def patterns(
    company: str = Query(..., min_length=1, max_length=255),
    state: str | None = Query(default=None, min_length=2, max_length=2),
    _user: User = Depends(require_admin_or_user),
    session: AsyncSession = Depends(get_db),
):
    return await analytics_service.patterns_for_company(session, company, state=state)


@router.get("/admin/analytics/refresh", response_model=AnalyticsRefreshRead | None)
async def latest_refresh(
    _admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
):
    return await analytics_service.latest_refresh(session)


@router.post(
    "/admin/analytics/refresh",
    response_model=TaskAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def trigger_refresh(
    background_tasks: BackgroundTasks,
    _admin: User = Depends(require_admin),
):
    task_id = enqueue_analytics_refresh(background_tasks)
    return TaskAccepted(task_id=task_id, status="PENDING")
