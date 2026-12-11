"""Celery tasks for V2 court forms, mail, responses and analytics."""

from __future__ import annotations

import uuid

from app.services.analytics_service import refresh_patterns
from app.services.court_form_service import generate_court_form
from app.services.mail_service import submit_batch
from app.services.response_service import analyze_response
from app.tasks.celery_app import celery_app
from app.tasks.session import run_task
from app.utils.logger import get_logger

logger = get_logger(__name__)


@celery_app.task(
    bind=True,
    name="court_forms.generate",
    max_retries=2,
    retry_backoff=True,
    retry_backoff_max=120,
    retry_jitter=True,
)
def generate_court_form_task(self, generated_id: str) -> str:
    parsed = uuid.UUID(generated_id)

    async def work(session):
        await generate_court_form(session, parsed)
        return generated_id

    try:
        return run_task(work)
    except Exception as exc:
        logger.warning(
            "court_form_task_retry",
            generated_id=generated_id,
            attempt=self.request.retries + 1,
            error=str(exc),
        )
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="mail.submit",
    max_retries=1,
    retry_backoff=True,
    retry_backoff_max=120,
    retry_jitter=True,
)
def submit_mail_task(self, batch_id: str) -> str:
    parsed = uuid.UUID(batch_id)

    async def work(session):
        await submit_batch(session, parsed)
        return batch_id

    try:
        return run_task(work)
    except Exception as exc:
        logger.warning(
            "mail_task_retry",
            batch_id=batch_id,
            attempt=self.request.retries + 1,
            error=str(exc),
        )
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="responses.analyze",
    max_retries=2,
    retry_backoff=True,
    retry_backoff_max=120,
    retry_jitter=True,
)
def analyze_response_task(self, response_id: str) -> str:
    parsed = uuid.UUID(response_id)

    async def work(session):
        await analyze_response(session, parsed)
        return response_id

    try:
        return run_task(work)
    except Exception as exc:
        logger.warning(
            "response_analysis_task_retry",
            response_id=response_id,
            attempt=self.request.retries + 1,
            error=str(exc),
        )
        raise self.retry(exc=exc)


@celery_app.task(name="analytics.refresh")
def refresh_analytics_task() -> dict:
    async def work(session):
        run = await refresh_patterns(session)
        return {"refresh_run_id": str(run.id), "rows_processed": run.rows_processed}

    return run_task(work)
