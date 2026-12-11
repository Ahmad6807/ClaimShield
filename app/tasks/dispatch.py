"""Task dispatch used by API endpoints."""

from __future__ import annotations

import uuid

from fastapi import BackgroundTasks

from app.config import settings
from app.models.enums import LetterTone
from app.tasks.local import (
    analyze_response_locally,
    generate_court_form_locally,
    generate_letter_locally,
    process_document_locally,
    refresh_analytics_locally,
    refresh_analytics_views_locally,
    submit_mail_locally,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)


def enqueue_document_processing(
    document_id: uuid.UUID, background_tasks: BackgroundTasks
) -> str:
    if settings.task_mode == "celery":
        try:
            from app.tasks.document_tasks import process_document_task

            async_result = process_document_task.delay(str(document_id))
            return async_result.id
        except Exception:
            # A broker outage should not lose the upload; process in-process so
            # the user still gets a usable document.
            logger.exception(
                "celery_document_dispatch_failed", document_id=str(document_id)
            )
    background_tasks.add_task(process_document_locally, document_id)
    return f"doc-{document_id}"


def enqueue_letter_generation(
    case_id: uuid.UUID,
    tone: LetterTone,
    version: int,
    background_tasks: BackgroundTasks,
) -> str:
    if settings.task_mode == "celery":
        try:
            from app.tasks.ai_tasks import generate_letter_task

            async_result = generate_letter_task.delay(str(case_id), tone.value, version)
            return async_result.id
        except Exception:
            logger.exception("celery_letter_dispatch_failed", case_id=str(case_id))
    background_tasks.add_task(generate_letter_locally, case_id, tone, version)
    return f"letter-{case_id}-{version}"


def enqueue_court_form_generation(
    generated_id: uuid.UUID, background_tasks: BackgroundTasks
) -> str:
    if settings.task_mode == "celery":
        try:
            from app.tasks.v2_tasks import generate_court_form_task

            return generate_court_form_task.delay(str(generated_id)).id
        except Exception:
            logger.exception(
                "celery_court_form_dispatch_failed", generated_id=str(generated_id)
            )
    background_tasks.add_task(generate_court_form_locally, generated_id)
    return f"court-form-{generated_id}"


def enqueue_mail_submission(
    batch_id: uuid.UUID, background_tasks: BackgroundTasks
) -> str:
    if settings.task_mode == "celery":
        try:
            from app.tasks.v2_tasks import submit_mail_task

            return submit_mail_task.delay(str(batch_id)).id
        except Exception:
            logger.exception("celery_mail_dispatch_failed", batch_id=str(batch_id))
    background_tasks.add_task(submit_mail_locally, batch_id)
    return f"mail-{batch_id}"


def enqueue_response_analysis(
    response_id: uuid.UUID, background_tasks: BackgroundTasks
) -> str:
    if settings.task_mode == "celery":
        try:
            from app.tasks.v2_tasks import analyze_response_task

            return analyze_response_task.delay(str(response_id)).id
        except Exception:
            logger.exception("celery_response_dispatch_failed", response_id=str(response_id))
    background_tasks.add_task(analyze_response_locally, response_id)
    return f"response-{response_id}"


def enqueue_materialized_view_refresh(background_tasks: BackgroundTasks) -> str:
    if settings.task_mode == "celery":
        try:
            from app.tasks.v3_tasks import refresh_analytics_views_task

            return refresh_analytics_views_task.delay().id
        except Exception:
            logger.exception("celery_materialized_view_dispatch_failed")
    background_tasks.add_task(refresh_analytics_views_locally)
    return "analytics-views-refresh"


def enqueue_analytics_refresh(background_tasks: BackgroundTasks) -> str:
    if settings.task_mode == "celery":
        try:
            from app.tasks.v2_tasks import refresh_analytics_task

            return refresh_analytics_task.delay().id
        except Exception:
            logger.exception("celery_analytics_dispatch_failed")
    background_tasks.add_task(refresh_analytics_locally)
    return "analytics-refresh"
