"""V3 analytics reads served from PostgreSQL materialized views."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.config import settings
from app.database import get_db
from app.models.user import User
from app.schemas.analytics_view import (
    CompanyLeaderboardRead,
    MaterializedViewRefreshRead,
    PatternViewRead,
)
from app.schemas.common import TaskAccepted
from app.services import analytics_service
from app.tasks.dispatch import enqueue_materialized_view_refresh

router = APIRouter(tags=["v3-analytics"])


@router.get("/analytics/patterns", response_model=list[PatternViewRead])
async def patterns(
    company: str | None = Query(default=None, max_length=255),
    state: str | None = Query(default=None, min_length=2, max_length=2),
    min_incidents: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    _user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    return await analytics_service.materialized_patterns(
        session,
        company=company,
        state=state,
        min_incidents=min_incidents,
        limit=limit,
    )


@router.get("/analytics/leaderboard", response_model=list[CompanyLeaderboardRead])
async def leaderboard(
    state: str | None = Query(default=None, min_length=2, max_length=2),
    min_incidents: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    _user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    return await analytics_service.materialized_company_leaderboard(
        session, state=state, min_incidents=min_incidents, limit=limit
    )


@router.post(
    "/admin/analytics/materialized-views/refresh",
    response_model=TaskAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def refresh_views(
    background_tasks: BackgroundTasks,
    _admin: User = Depends(require_admin),
):
    task_id = enqueue_materialized_view_refresh(background_tasks)
    return TaskAccepted(task_id=task_id, status="PENDING")


@router.get(
    "/admin/analytics/materialized-views",
    response_model=MaterializedViewRefreshRead,
)
async def view_status(
    _admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
):
    """Report the last refresh mode and row counts (cheap read)."""

    patterns = await analytics_service.materialized_patterns(session, limit=1)
    leaderboard = await analytics_service.materialized_company_leaderboard(
        session, limit=1
    )
    return MaterializedViewRefreshRead(
        mode=analytics_service.analytics_backend(session),
        views=[
            settings.materialized_denial_patterns_view,
            settings.materialized_company_leaderboard_view,
        ],
        rows_processed=len(patterns) + len(leaderboard),
    )
