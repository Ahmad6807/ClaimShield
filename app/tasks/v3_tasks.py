"""V3 Celery tasks: materialized-view refresh."""

from __future__ import annotations

from app.services.analytics_service import refresh_materialized_views
from app.tasks.celery_app import celery_app
from app.tasks.session import run_task
from app.utils.logger import get_logger

logger = get_logger(__name__)


@celery_app.task(name="analytics.refresh_views")
def refresh_analytics_views_task() -> dict:
    async def work(session):
        return await refresh_materialized_views(session)

    return run_task(work)
